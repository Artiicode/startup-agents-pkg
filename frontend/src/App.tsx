import React, { useEffect, useMemo, useRef, useState } from 'react'

const API_BASE = (import.meta as any).env.VITE_API_BASE_URL || 'http://localhost:8000'

type Project = { id: string, name: string, goal: string, agents: {id:string,name:string,role:string}[] }
type EventMsg = { type: string, sender?: string, content?: string }

export default function App() {
  const [projectName, setProjectName] = useState('My Project')
  const [projectGoal, setProjectGoal] = useState('Build a company website landing page with a simple contact form.')
  const [projectId, setProjectId] = useState<string | null>(null)
  const [project, setProject] = useState<Project | null>(null)

  const [messages, setMessages] = useState<{sender:string, content:string}[]>([])
  const [input, setInput] = useState('')

  const wsRef = useRef<WebSocket | null>(null)

  const connectWs = (pid: string) => {
    const ws = new WebSocket(`${API_BASE.replace('http', 'ws')}/ws/${pid}`)
    ws.onmessage = (ev) => {
      try {
        const data = JSON.parse(ev.data) as EventMsg
        if (data.type === 'message' && data.sender && data.content) {
          setMessages((m) => [...m, { sender: data.sender!, content: data.content! }])
        }
      } catch {}
    }
    wsRef.current = ws
  }

  const createProject = async () => {
    const res = await fetch(`${API_BASE}/api/projects`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: projectName, goal: projectGoal })
    })
    const data = await res.json()
    const pid = data.project_id as string
    setProjectId(pid)
    connectWs(pid)
    await refreshProject(pid)
  }

  const refreshProject = async (pid: string) => {
    const res = await fetch(`${API_BASE}/api/projects/${pid}`)
    const data = await res.json()
    setProject(data)
  }

  const spawnAgents = async () => {
    if (!projectId) return
    await fetch(`${API_BASE}/api/projects/${projectId}/plan_spawn`, { method: 'POST' })
    await refreshProject(projectId)
  }

  const autoTasks = async () => {
    if (!projectId) return
    await fetch(`${API_BASE}/api/projects/${projectId}/auto_tasks`, { method: 'POST' })
  }

  const send = () => {
    if (!projectId || !input.trim()) return
    setMessages((m) => [...m, { sender: 'user', content: input }])
    wsRef.current?.send(JSON.stringify({ type: 'user_message', content: input }))
    setInput('')
  }

  return (
    <div style={{ fontFamily: 'system-ui', padding: 16, maxWidth: 900, margin: '0 auto' }}>
      <h2>AgentOS</h2>

      {!projectId ? (
        <div style={{ display: 'grid', gap: 8 }}>
          <label>
            Project name
            <input value={projectName} onChange={(e) => setProjectName(e.target.value)} style={{ width: '100%' }} />
          </label>
          <label>
            Goal
            <textarea value={projectGoal} onChange={(e) => setProjectGoal(e.target.value)} style={{ width: '100%', height: 80 }} />
          </label>
          <button onClick={createProject}>Create Project</button>
          <div style={{ opacity: 0.7, fontSize: 12 }}>
            Tip: after creating, click Spawn Agents to start role workers.
          </div>
        </div>
      ) : (
        <>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
            <div>
              <div style={{ fontWeight: 700 }}>{project?.name}</div>
              <div style={{ opacity: 0.8, fontSize: 12 }}>ID: {projectId}</div>
              <div style={{ marginTop: 6 }}>{project?.goal}</div>
            </div>
            <div style={{ display: 'flex', gap: 8 }}>
              <button onClick={spawnAgents}>Plan & Spawn Agents</button>
              <button onClick={autoTasks}>Auto Tasks</button>
            </div>
          </div>

          <div style={{ marginTop: 12, display: 'grid', gridTemplateColumns: '1fr 2fr', gap: 12 }}>
            <div style={{ border: '1px solid #ddd', borderRadius: 8, padding: 12 }}>
              <div style={{ fontWeight: 700, marginBottom: 8 }}>Agents</div>
              {project?.agents?.map(a => (
                <div key={a.id} style={{ marginBottom: 6 }}>
                  <div style={{ fontWeight: 600 }}>{a.name}</div>
                  <div style={{ opacity: 0.7, fontSize: 12 }}>{a.role}</div>
                </div>
              ))}
            </div>

            <div style={{ border: '1px solid #ddd', borderRadius: 8, padding: 12, display: 'flex', flexDirection: 'column', height: 520 }}>
              <div style={{ flex: 1, overflow: 'auto', display: 'grid', gap: 10, paddingRight: 6 }}>
                {messages.map((m, idx) => (
                  <div key={idx}>
                    <div style={{ fontSize: 12, opacity: 0.7 }}>{m.sender}</div>
                    <div style={{ whiteSpace: 'pre-wrap' }}>{m.content}</div>
                  </div>
                ))}
              </div>
              <div style={{ display: 'flex', gap: 8, marginTop: 8 }}>
                <input
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  onKeyDown={(e) => { if (e.key === 'Enter') send() }}
                  style={{ flex: 1 }}
                  placeholder="Ask the orchestrator…"
                />
                <button onClick={send}>Send</button>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  )
}
