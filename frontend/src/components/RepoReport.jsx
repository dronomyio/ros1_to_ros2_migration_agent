import { useState, useEffect, useCallback } from 'react'
import { useParams } from 'react-router-dom'
import ReactMarkdown from 'react-markdown'
import InstructionPanel from './InstructionPanel'

const TIER = {
  // Tier 1 — sed-replaceable, bulk approve immediately
  'Logging Macro': 1, 'Logging Macro Stream': 1, 'Logging Header': 1,
  'Core Header': 1, 'Time Header': 1, 'Assert Header': 1,
  'Serialization Header': 1, 'Message Traits Header': 1, 'Message Event Header': 1,
  'ros::ok': 1, 'ros::spin': 1, 'ros::init': 1,
  // Tier 2 — file-level review then bulk approve
  'NodeHandle': 2, 'Publisher': 2, 'Subscriber': 2,
  'ros::Time': 2, 'ros::Rate': 2, 'ros::Duration': 2, 'ros::Timer': 2,
  'TF Header (old)': 2, 'TF Types': 2, 'TF Conversions (old)': 2,
  'Eigen Conversions': 2, 'Message Filters': 2,
  'Nodelet Header': 2, 'Nodelet XML Tag': 2,
  'rospy': 2,
  'catkin build tool': 2, 'catkin find_package': 2, 'catkin_package macro': 2,
  'catkin_INCLUDE_DIRS': 2, 'catkin_LIBRARIES link': 2, 'catkin_add_gtest': 2,
  'catkin_metapackage': 2,
  'generate_messages': 2, 'add_message_files': 2, 'add_service_files': 2, 'add_action_files': 2,
  'ROS1 launch root tag': 2, 'ROS1 node launch tag': 2,
  'launch arg tag': 2, 'launch group tag': 2, 'launch include tag': 2,
  'param tag': 2, 'rosparam tag': 2, 'respawn attribute': 2,
  // Tier 3 — needs individual judgment
  'Nodelet Class': 3, 'Pluginlib': 3,
  'Actionlib': 3, 'SMACH (ROS1)': 3,
  'Dynamic Reconfigure': 3, 'ServiceServer': 3, 'ServiceClient': 3,
}

const TIER_LABEL = {
  1: { label: 'Tier 1 — sed-replaceable', color: 'bg-green-50 text-green-700 border-green-200', dot: 'bg-green-400' },
  2: { label: 'Tier 2 — file-level review', color: 'bg-blue-50 text-blue-700 border-blue-200', dot: 'bg-blue-400' },
  3: { label: 'Tier 3 — needs judgment', color: 'bg-red-50 text-red-700 border-red-200', dot: 'bg-red-400' },
}

const BULK_INSTRUCTIONS = {
  'Logging Macro':         'ROS_INFO(msg) → RCLCPP_INFO(get_logger(), msg)\nROS_WARN(msg) → RCLCPP_WARN(get_logger(), msg)\nROS_ERROR(msg) → RCLCPP_ERROR(get_logger(), msg)\nROS_DEBUG(msg) → RCLCPP_DEBUG(get_logger(), msg)',
  'Logging Macro Stream':  'ROS_INFO_STREAM(x) → RCLCPP_INFO_STREAM(get_logger(), x)\nROS_WARN_STREAM(x) → RCLCPP_WARN_STREAM(get_logger(), x)\nROS_ERROR_STREAM(x) → RCLCPP_ERROR_STREAM(get_logger(), x)',
  'Core Header':           '#include <ros/ros.h> → #include <rclcpp/rclcpp.hpp>',
  'Logging Header':        '#include <ros/console.h> → #include <rclcpp/logging.hpp>',
  'Time Header':           '#include <ros/time.h> → #include <rclcpp/time.hpp>',
  'Assert Header':         '#include <ros/assert.h> → #include <rcutils/error_handling.h>',
  'Serialization Header':  '#include <ros/serialization.h> → #include <rosidl_runtime_cpp/traits.hpp>',
  'Message Traits Header': '#include <ros/message_traits.h> → #include <rosidl_runtime_cpp/traits.hpp>',
  'Message Event Header':  '#include <ros/message_event.h> → use rclcpp::MessageInfo instead',
  'ros::ok':               'ros::ok() → rclcpp::ok()',
  'ros::spin':             'ros::spin() → rclcpp::spin(node_shared_ptr)',
  'ros::init':             'ros::init(argc, argv, "name") → rclcpp::init(argc, argv)',
  'ros::Time':             'ros::Time::now() → node->now()  (inside Node) or rclcpp::Clock().now() (standalone)\nros::Time(sec, nsec) → rclcpp::Time(sec, nsec, RCL_ROS_TIME)\nros::Time(0) → rclcpp::Time(0)',
  'ros::Duration':         'ros::Duration(sec) → rclcpp::Duration::from_seconds(sec)\nros::Duration(sec, nsec) → rclcpp::Duration(sec, nsec)',
  'ros::Rate':             'ros::Rate r(hz) → rclcpp::Rate r(hz)',
  'ros::Timer':            'nh.createTimer(ros::Duration(t), cb, this) → create_wall_timer(std::chrono::duration<double>(t), std::bind(&Class::cb, this))',
  'NodeHandle':            'ros::NodeHandle nh("~") → use this node directly\nnh.param<T>(k, v, d) → declare_parameter<T>(k, d); get_parameter(k, v)\nnh.advertise<T>(topic, q) → create_publisher<T>(topic, q)\nnh.subscribe(topic, q, cb, this) → create_subscription<T>(topic, q, cb)',
  'Publisher':             'ros::Publisher → rclcpp::Publisher<T>::SharedPtr\nnh.advertise<T>(topic, q) → create_publisher<T>(topic, rclcpp::QoS(q))',
  'Subscriber':            'ros::Subscriber → rclcpp::Subscription<T>::SharedPtr\nnh.subscribe(topic, q, cb, this) → create_subscription<T>(topic, rclcpp::QoS(q), cb)',
  'TF Header (old)':       '#include <tf/transform_listener.h> → #include <tf2_ros/transform_listener.h>\n#include <tf/transform_broadcaster.h> → #include <tf2_ros/transform_broadcaster.h>\n#include <tf/transform_datatypes.h> → #include <tf2/LinearMath/Quaternion.h>',
  'TF Types':              'tf::Transform → tf2::Transform\ntf::Quaternion → tf2::Quaternion\ntf::Matrix3x3 → tf2::Matrix3x3\ntf::Vector3 → tf2::Vector3',
  'TF Conversions (old)':  'tf_conversions → tf2_geometry_msgs\ntf::quaternionMsgToTF(msg, q) → tf2::fromMsg(msg, q)\ntf::quaternionTFToMsg(q, msg) → msg = tf2::toMsg(q)',
  'Eigen Conversions':     '#include <eigen_conversions/eigen_msg.h> → #include <tf2_eigen/tf2_eigen.hpp>',
  'Message Filters':       'message_filters has a ROS2 port — include paths stay the same.\nUpdate CMakeLists: find_package(message_filters REQUIRED)',
  'Nodelet Header':        '#include <nodelet/nodelet.h> → #include <rclcpp/rclcpp.hpp>',
  'Nodelet XML Tag':       'nodelet_plugin.xml → remove.\nUse RCLCPP_COMPONENTS_REGISTER_NODE(ClassName) macro in source + CMakeLists.',
  'rospy':                 'import rospy → import rclpy\nrospy.init_node("x") → rclpy.init(); node = rclpy.create_node("x")\nrospy.spin() → rclpy.spin(node)',
  'catkin build tool':     'package.xml: <buildtool_depend>catkin</buildtool_depend> → <buildtool_depend>ament_cmake</buildtool_depend>',
  'catkin find_package':   'find_package(catkin REQUIRED COMPONENTS ...) → find_package(ament_cmake REQUIRED)\nThen find_package(<dep> REQUIRED) for each dependency individually',
  'catkin_package macro':  'catkin_package(CATKIN_DEPENDS ...) → ament_package()\nMove deps to ament_target_dependencies(target dep1 dep2) per target',
  'catkin_INCLUDE_DIRS':   'target_include_directories(t PRIVATE ${catkin_INCLUDE_DIRS}) → ament_target_dependencies(t dep1 dep2)',
  'catkin_LIBRARIES link': 'target_link_libraries(t ${catkin_LIBRARIES}) → ament_target_dependencies(t dep1 dep2)',
  'catkin_add_gtest':      'catkin_add_gtest(test_name test.cpp) → ament_add_gtest(test_name test.cpp)',
  'catkin_metapackage':    'catkin_metapackage() → ament_package() with no targets in CMakeLists',
  'generate_messages':     'generate_messages(DEPENDENCIES std_msgs) → remove — absorbed into rosidl_generate_interfaces()',
  'add_message_files':     'add_message_files(FILES X.msg) → rosidl_generate_interfaces(${PROJECT_NAME} "msg/X.msg" DEPENDENCIES std_msgs)',
  'add_service_files':     'add_service_files(FILES X.srv) → rosidl_generate_interfaces(${PROJECT_NAME} "srv/X.srv" DEPENDENCIES std_msgs)',
  'add_action_files':      'add_action_files(FILES X.action) → rosidl_generate_interfaces(${PROJECT_NAME} "action/X.action" DEPENDENCIES action_msgs)',
  'ROS1 launch root tag':  'Rewrite as Python: from launch import LaunchDescription\ndef generate_launch_description(): return LaunchDescription([...])',
  'ROS1 node launch tag':  '<node pkg="x" type="y" name="z"> → Node(package="x", executable="y", name="z", parameters=[...])',
  'launch arg tag':        '<arg name="x" default="y"/> → DeclareLaunchArgument("x", default_value="y")\nReference: LaunchConfiguration("x")',
  'launch group tag':      '<group ns="robot"> → GroupAction([PushROSNamespace("robot"), ...])',
  'launch include tag':    '<include file="$(find pkg)/launch/x.launch"/> → IncludeLaunchDescription(PythonLaunchDescriptionSource([FindPackageShare("pkg"), "/launch/x.launch.py"]))',
  'param tag':             '<param name="x" value="y"/> → parameters=[{"x": "y"}] in Node()',
  'rosparam tag':          '<rosparam file="$(find pkg)/config/x.yaml"/> → parameters=[PathJoinSubstitution([FindPackageShare("pkg"), "config", "x.yaml"])]',
  'respawn attribute':     'respawn="true" → respawn=True in Node()\nrespawn_delay="30" → respawn_delay=30.0',
}

export default function RepoReport({ repos }) {
  const { id } = useParams()
  const repo = repos.find(r => r.id === id)

  const [activeView, setActiveView]   = useState('findings')
  const [markdown,   setMarkdown]     = useState('')
  const [mdLoading,  setMdLoading]    = useState(false)
  const [mdError,    setMdError]      = useState('')
  const [findings,   setFindings]     = useState([])
  const [files,      setFiles]        = useState([])
  const [packages,   setPackages]     = useState([])
  const [total,      setTotal]        = useState(0)
  const [page,       setPage]         = useState(1)
  const [loading,    setLoading]      = useState(false)
  const [filters,    setFilters]      = useState({ severity: '', file: '', category: '', status: '' })
  const [selected,   setSelected]     = useState(null)
  const [reportMeta, setReportMeta]   = useState(null)
  const [selectedRows,  setSelectedRows]  = useState(new Set())
  const [bulkLoading,   setBulkLoading]   = useState(false)
  const [bulkFeedback,  setBulkFeedback]  = useState('')

  useEffect(() => {
    if (!id) return
    fetch(`/api/reports/${id}`).then(r => r.json()).then(setReportMeta).catch(() => {})
    fetch(`/api/reports/${id}/files`).then(r => r.json()).then(setFiles).catch(() => {})
    fetch(`/api/reports/${id}/packages`).then(r => r.json()).then(setPackages).catch(() => {})
  }, [id])

  useEffect(() => {
    if (activeView !== 'evaluation' && activeView !== 'migration') return
    setMdLoading(true); setMdError('')
    const type = activeView === 'evaluation' ? 'evaluation' : 'migration'
    fetch(`/api/reports/${id}/markdown/${type}`)
      .then(r => r.ok ? r.json() : Promise.reject(r.status))
      .then(d => { setMarkdown(d.content); setMdLoading(false) })
      .catch(err => { setMdError(err === 404 ? 'Run analysis first.' : 'Failed to load.'); setMdLoading(false) })
  }, [id, activeView])

  const loadFindings = useCallback(async (p = 1) => {
    setLoading(true)
    setSelectedRows(new Set())
    const params = new URLSearchParams({ page: p, page_size: 50 })
    if (filters.severity) params.set('severity', filters.severity)
    if (filters.file)     params.set('file', filters.file)
    if (filters.category) params.set('category', filters.category)
    if (filters.status)   params.set('status', filters.status)
    const r = await fetch(`/api/reports/${id}/findings?${params}`)
    const d = await r.json()
    setFindings(d.findings || [])
    setTotal(d.total || 0)
    setPage(p)
    setLoading(false)
  }, [id, filters])

  useEffect(() => { if (activeView === 'findings') loadFindings(1) }, [activeView, loadFindings])

  async function setFindingStatus(f, status) {
    await fetch('/api/annotations', {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ repo: id, file: f.file, line: f.line,
                             category: f.category, status,
                             note: f.annotation?.note || '',
                             instruction: f.annotation?.instruction || '' }),
    })
    loadFindings(page)
  }

  function toggleRow(key) {
    setSelectedRows(prev => { const n = new Set(prev); n.has(key) ? n.delete(key) : n.add(key); return n })
  }

  function toggleAll() {
    setSelectedRows(selectedRows.size === findings.length ? new Set() : new Set(findings.map(f => `${f.file}:${f.line}:${f.category}`)))
  }

  async function bulkMarkAllFiltered(status) {
    setBulkLoading(true)
    const r = await fetch('/api/annotations/bulk', {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        repo: id, status,
        instruction: BULK_INSTRUCTIONS[filters.category] || '',
        note: TIER[filters.category] === 1 ? 'Bulk marked — sed-replaceable' : '',
        severity: filters.severity || null,
        category: filters.category || null,
        file_filter: filters.file || null,
      }),
    })
    const d = await r.json()
    setBulkFeedback(`✓ ${d.updated} findings marked ${status}`)
    setBulkLoading(false)
    setTimeout(() => setBulkFeedback(''), 4000)
    loadFindings(1)
  }

  async function bulkMarkSelected(status) {
    if (selectedRows.size === 0) return
    setBulkLoading(true)
    const autoInstruction = BULK_INSTRUCTIONS[filters.category] || ''
    let count = 0
    for (const f of findings) {
      const key = `${f.file}:${f.line}:${f.category}`
      if (!selectedRows.has(key)) continue
      await fetch('/api/annotations', {
        method: 'POST', headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ repo: id, file: f.file, line: f.line, category: f.category,
                               status, instruction: autoInstruction, note: f.annotation?.note || '' }),
      })
      count++
    }
    setBulkFeedback(`✓ ${count} findings marked ${status}`)
    setBulkLoading(false)
    setTimeout(() => setBulkFeedback(''), 3000)
    loadFindings(page)
  }

  const high   = reportMeta?.source_findings?.filter(f => f.severity === 'HIGH').length || 0
  const medium = reportMeta?.source_findings?.filter(f => f.severity === 'MEDIUM').length || 0
  const categories = [...new Set((reportMeta?.source_findings || []).map(f => f.category))].sort()

  const currentTier = TIER[filters.category]
  const tierInfo    = currentTier ? TIER_LABEL[currentTier] : null
  const allSelected = findings.length > 0 && selectedRows.size === findings.length

  const TABS = [
    { id: 'findings',   label: 'Findings table',   note: `${total || high + medium}` },
    { id: 'evaluation', label: 'Full evaluation',   note: 'ROS1 + modern arch' },
    { id: 'files',      label: 'By file',           note: `${files.length}` },
    { id: 'packages',   label: 'Packages',          note: `${packages.length}` },
    { id: 'migration',  label: 'ROS1→ROS2 report',  note: 'legacy' },
  ]

  return (
    <div className="flex h-full overflow-hidden">
      <div className={`flex-1 overflow-y-auto ${selected ? 'max-w-[60%]' : ''}`}>
        <div className="p-6">
          <div className="flex items-start justify-between mb-4">
            <div>
              <h1 className="text-lg font-semibold text-gray-900">{repo?.short}</h1>
              <p className="text-xs text-gray-400 font-mono mt-0.5">{id}</p>
            </div>
            <div className="flex items-center gap-2 flex-wrap justify-end">
              <span className="sev-high">{high} HIGH</span>
              <span className="sev-medium">{medium} MEDIUM</span>
              <span className="text-xs text-gray-400">{reportMeta?.launch_files?.length || 0} launch files</span>
              <span className="text-xs text-gray-400">{packages.length} packages</span>
            </div>
          </div>

          <div className="flex gap-1 mb-5 border-b border-gray-200 overflow-x-auto">
            {TABS.map(t => (
              <button key={t.id} onClick={() => setActiveView(t.id)}
                className={`px-4 py-2 text-sm whitespace-nowrap transition-colors shrink-0 ${
                  activeView === t.id ? 'border-b-2 border-indigo-600 text-indigo-600 font-medium -mb-px' : 'text-gray-500 hover:text-gray-700'}`}>
                {t.label}<span className="ml-1.5 text-xs text-gray-400">({t.note})</span>
              </button>
            ))}
          </div>

          {(activeView === 'evaluation' || activeView === 'migration') && (
            <div>
              {mdLoading && <div className="text-sm text-gray-400 py-12 text-center animate-pulse">Loading…</div>}
              {mdError   && <div className="text-sm text-amber-600 bg-amber-50 border border-amber-200 rounded-xl p-4">{mdError}</div>}
              {!mdLoading && !mdError && markdown && (
                <div className="prose prose-sm max-w-none prose-headings:font-semibold prose-headings:text-gray-800 prose-h1:text-xl prose-h2:text-lg prose-h3:text-base prose-code:bg-gray-100 prose-code:px-1.5 prose-code:py-0.5 prose-code:rounded prose-code:text-xs prose-code:font-mono prose-table:text-xs prose-th:bg-gray-50 prose-th:font-semibold prose-td:align-top prose-blockquote:border-indigo-300 prose-blockquote:text-gray-500 prose-a:text-indigo-600">
                  <ReactMarkdown>{markdown}</ReactMarkdown>
                </div>
              )}
            </div>
          )}

          {activeView === 'findings' && (
            <>
              <div className="flex gap-2 mb-3 flex-wrap">
                <select value={filters.severity} onChange={e => setFilters(f => ({...f, severity: e.target.value}))}
                  className="text-sm border border-gray-200 rounded-lg px-2 py-1.5 bg-white">
                  <option value="">All severities</option>
                  <option value="HIGH">HIGH</option>
                  <option value="MEDIUM">MEDIUM</option>
                </select>
                <select value={filters.category} onChange={e => setFilters(f => ({...f, category: e.target.value}))}
                  className="text-sm border border-gray-200 rounded-lg px-2 py-1.5 bg-white">
                  <option value="">All categories</option>
                  {categories.map(c => <option key={c} value={c}>{c}</option>)}
                </select>
                <select value={filters.status} onChange={e => setFilters(f => ({...f, status: e.target.value}))}
                  className="text-sm border border-gray-200 rounded-lg px-2 py-1.5 bg-white">
                  <option value="">All status</option>
                  <option value="pending">Pending</option>
                  <option value="done">Done</option>
                  <option value="skip">Skip</option>
                  <option value="needs_review">Needs review</option>
                </select>
                <input placeholder="Filter by file…" value={filters.file}
                  onChange={e => setFilters(f => ({...f, file: e.target.value}))}
                  className="text-sm border border-gray-200 rounded-lg px-2 py-1.5 flex-1 min-w-36" />
                <button onClick={() => setFilters({ severity:'', file:'', category:'', status:'' })}
                  className="btn text-gray-400 text-sm">Clear</button>
              </div>

              {filters.category && tierInfo && (
                <div className={`flex items-center justify-between px-3 py-2 rounded-lg border mb-3 ${tierInfo.color}`}>
                  <div className="flex items-center gap-2 text-xs font-medium">
                    <span className={`w-2 h-2 rounded-full ${tierInfo.dot}`} />
                    <span>{tierInfo.label}</span>
                    {currentTier === 1 && <span className="font-normal">— identical fix, safe to bulk approve</span>}
                    {currentTier === 2 && <span className="font-normal">— review per file, then bulk approve</span>}
                    {currentTier === 3 && <span className="font-normal">— needs individual judgment, no bulk</span>}
                  </div>
                  {currentTier !== 3 && (
                    <div className="flex gap-2">
                      <button onClick={() => bulkMarkAllFiltered('done')} disabled={bulkLoading}
                        className={`text-xs px-3 py-1 rounded-lg text-white font-medium disabled:opacity-50 ${currentTier === 1 ? 'bg-green-600 hover:bg-green-700' : 'bg-blue-600 hover:bg-blue-700'}`}>
                        {bulkLoading ? '…' : `✓ Mark all ${total} done`}
                      </button>
                      <button onClick={() => bulkMarkAllFiltered('skip')} disabled={bulkLoading}
                        className="text-xs px-3 py-1 rounded-lg bg-gray-200 text-gray-600 font-medium hover:bg-gray-300 disabled:opacity-50">
                        {bulkLoading ? '…' : `— Skip all ${total}`}
                      </button>
                    </div>
                  )}
                </div>
              )}

              {selectedRows.size > 0 && (
                <div className="flex items-center justify-between px-3 py-2 bg-indigo-50 border border-indigo-200 rounded-lg mb-3">
                  <span className="text-xs font-medium text-indigo-700">{selectedRows.size} of {findings.length} selected</span>
                  <div className="flex gap-2">
                    <button onClick={() => bulkMarkSelected('done')} disabled={bulkLoading}
                      className="text-xs px-3 py-1 rounded-lg bg-green-600 text-white font-medium hover:bg-green-700 disabled:opacity-50">
                      ✓ Mark selected done
                    </button>
                    <button onClick={() => bulkMarkSelected('skip')} disabled={bulkLoading}
                      className="text-xs px-3 py-1 rounded-lg bg-gray-500 text-white font-medium hover:bg-gray-600 disabled:opacity-50">
                      — Skip selected
                    </button>
                    <button onClick={() => setSelectedRows(new Set())}
                      className="text-xs px-2 py-1 rounded-lg border border-indigo-200 text-indigo-600 hover:bg-indigo-100">Clear</button>
                  </div>
                </div>
              )}

              {bulkFeedback && (
                <div className="px-3 py-2 bg-green-50 border border-green-200 rounded-lg mb-3 text-xs text-green-700 font-medium">
                  {bulkFeedback}
                </div>
              )}

              {loading
                ? <div className="text-sm text-gray-400 py-8 text-center">Loading…</div>
                : <div className="border border-gray-200 rounded-xl overflow-hidden">
                    <table className="w-full text-xs">
                      <thead className="bg-gray-50 border-b border-gray-200">
                        <tr>
                          <th className="px-3 py-2.5 text-left">
                            <input type="checkbox" checked={allSelected} onChange={toggleAll} className="rounded border-gray-300 cursor-pointer" />
                          </th>
                          <th className="px-3 py-2.5 text-left font-medium text-gray-500">Sev</th>
                          <th className="px-3 py-2.5 text-left font-medium text-gray-500">Category</th>
                          <th className="px-3 py-2.5 text-left font-medium text-gray-500">File : line</th>
                          <th className="px-3 py-2.5 text-left font-medium text-gray-500">ROS2 equivalent</th>
                          <th className="px-3 py-2.5 text-left font-medium text-gray-500">Status</th>
                          <th className="px-3 py-2.5 text-left font-medium text-gray-500">Actions</th>
                        </tr>
                      </thead>
                      <tbody>
                        {findings.map((f, i) => {
                          const key    = `${f.file}:${f.line}:${f.category}`
                          const status = f.annotation?.status || 'pending'
                          const isSel  = selectedRows.has(key)
                          const isCurr = selected?.file === f.file && selected?.line === f.line && selected?.category === f.category
                          return (
                            <tr key={i} onClick={() => setSelected(isCurr ? null : f)}
                              className={`border-b border-gray-100 hover:bg-gray-50 cursor-pointer transition-colors ${isSel || isCurr ? 'bg-indigo-50' : ''}`}>
                              <td className="px-3 py-2" onClick={e => { e.stopPropagation(); toggleRow(key) }}>
                                <input type="checkbox" checked={isSel} readOnly className="rounded border-gray-300 cursor-pointer" />
                              </td>
                              <td className="px-3 py-2"><span className={f.severity==='HIGH' ? 'sev-high' : 'sev-medium'}>{f.severity}</span></td>
                              <td className="px-3 py-2 font-medium text-gray-700">{f.category}</td>
                              <td className="px-3 py-2">
                                <div className="font-mono text-gray-600 truncate max-w-[140px]">{f.file.split('/').slice(-2).join('/')}</div>
                                <div className="text-gray-400">:{f.line}</div>
                              </td>
                              <td className="px-3 py-2 text-gray-500 font-mono truncate max-w-[140px]">{f.ros2_equivalent}</td>
                              <td className="px-3 py-2"><span className={`status-${status}`}>{status}</span></td>
                              <td className="px-3 py-2" onClick={e => e.stopPropagation()}>
                                <div className="flex gap-1">
                                  <button onClick={() => setFindingStatus(f,'done')} className="px-2 py-0.5 text-xs rounded bg-green-50 text-green-700 hover:bg-green-100">✓</button>
                                  <button onClick={() => setFindingStatus(f,'skip')} className="px-2 py-0.5 text-xs rounded bg-gray-100 text-gray-500 hover:bg-gray-200">—</button>
                                  <button onClick={() => setSelected(f)} className="px-2 py-0.5 text-xs rounded bg-indigo-50 text-indigo-600 hover:bg-indigo-100">AI ✦</button>
                                </div>
                              </td>
                            </tr>
                          )
                        })}
                      </tbody>
                    </table>
                  </div>}

              {total > 50 && (
                <div className="flex items-center justify-between mt-4 text-xs text-gray-500">
                  <span>{total} total findings</span>
                  <div className="flex gap-2">
                    <button disabled={page===1} onClick={() => loadFindings(page-1)} className="btn disabled:opacity-40">← Prev</button>
                    <span className="px-2 py-1">Page {page}</span>
                    <button disabled={page*50>=total} onClick={() => loadFindings(page+1)} className="btn disabled:opacity-40">Next →</button>
                  </div>
                </div>
              )}
            </>
          )}

          {activeView === 'files' && (
            <div className="space-y-2">
              {files.map((f, i) => (
                <button key={i} onClick={() => { setActiveView('findings'); setFilters(prev => ({...prev, file: f.file.split('/').pop()})) }}
                  className="w-full card text-left hover:border-indigo-200 transition-colors">
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs text-gray-700 truncate">{f.file}</span>
                    <div className="flex gap-2 shrink-0 ml-4">
                      {f.high   > 0 && <span className="sev-high">{f.high}</span>}
                      {f.medium > 0 && <span className="sev-medium">{f.medium}</span>}
                    </div>
                  </div>
                </button>
              ))}
            </div>
          )}

          {activeView === 'packages' && (
            <div className="grid grid-cols-2 gap-3">
              {packages.map((p, i) => (
                <div key={i} className="card">
                  <div className="font-medium text-gray-800 text-sm mb-1">{p.name}</div>
                  <div className="text-xs text-gray-400 font-mono mb-2">{p.build_tool} → ament_cmake</div>
                  <div className="space-y-1">
                    {p.ros1_deps?.slice(0, 6).map((dep, j) => (
                      <div key={j} className="flex items-center gap-2 text-xs">
                        <span className="text-red-400 font-mono">{dep}</span>
                        <span className="text-gray-300">→</span>
                        <span className="text-green-600 font-mono">{p.ros2_deps?.[j] || dep}</span>
                      </div>
                    ))}
                    {(p.ros1_deps?.length || 0) > 6 && <div className="text-xs text-gray-400">+{p.ros1_deps.length - 6} more</div>}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {selected && (
        <InstructionPanel finding={selected} repo={id}
          onClose={() => setSelected(null)}
          onSave={() => loadFindings(page)} />
      )}
    </div>
  )
}

