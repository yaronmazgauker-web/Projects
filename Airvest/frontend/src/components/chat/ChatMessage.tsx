import { AnalysisCharts } from '../analytics/AnalysisCharts'
import { useState } from 'react'
import { Plane, Copy, User } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import type { ChatMessage as Message } from '../../types/api'
export function ChatMessage({message,onInspect}:{message:Message;onInspect:()=>void}){const [copy,setCopy]=useState('Copy');const assistant=message.role==='assistant';return <article className={`message ${assistant?'assistant':'user'}`}><div className="message-heading"><span className="avatar">{assistant?<Plane size={17}/>:<User size={17}/>}</span><strong>{assistant?'Airvest':'You'}</strong></div><div className="markdown">{assistant?<ReactMarkdown remarkPlugins={[remarkGfm]} components={{table:({children})=><div className="table-scroll"><table>{children}</table></div>}}>{message.content}</ReactMarkdown>:<p className="user-text">{message.content}</p>}</div>{assistant&&<AnalysisCharts artifacts={message.response?.artifacts}/>}{assistant&&<div className="message-actions"><button onClick={async()=>{try{await navigator.clipboard.writeText(message.content);setCopy('Copied')}catch{setCopy('Copy unavailable')}}}><Copy size={14}/>{copy}</button>{message.response&&<button onClick={onInspect}>Analysis details · {message.response.tool_calls?.length??0} tools</button>}</div>}</article>}
