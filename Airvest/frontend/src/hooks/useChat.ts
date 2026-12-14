import { useEffect, useRef, useState } from 'react'
import { sendChatMessage } from '../api/chat'
import type { ChatMessage } from '../types/api'
export interface Conversation { id:string; title:string; messages:ChatMessage[] }
const KEY='airvest.conversations.v1'
const fresh=():Conversation=>({id:crypto.randomUUID(),title:'New analysis',messages:[]})
function restore():{chats:Conversation[]; active:string}{try{const x=JSON.parse(localStorage.getItem(KEY)||'null');if(x && Array.isArray(x.chats)&&x.chats.length&&x.chats.every((c:Conversation)=>typeof c.id==='string'&&typeof c.title==='string'&&Array.isArray(c.messages)&&c.messages.every(m=>typeof m.content==='string'&&typeof m.id==='string'&&['user','assistant'].includes(m.role))))return {chats:x.chats,active:x.chats.some((c:Conversation)=>c.id===x.active)?x.active:x.chats[0].id}}catch{/* unavailable storage */}const c=fresh();return {chats:[c],active:c.id}}
export function useChat(){
 const [store,setStore]=useState(restore);const [isLoading,setIsLoading]=useState(false);const [error,setError]=useState<string|null>(null);const [storageError,setStorageError]=useState(false);const controllerRef=useRef<AbortController|null>(null)
 const messages=store.chats.find(c=>c.id===store.active)?.messages??[]
 useEffect(()=>{let failed=false;try{localStorage.setItem(KEY,JSON.stringify(store))}catch{failed=true}let active=true;queueMicrotask(()=>{if(active)setStorageError(failed)});return ()=>{active=false}},[store])
 function update(id:string,fn:(c:Conversation)=>Conversation){setStore(s=>({...s,chats:s.chats.map(c=>c.id===id?fn(c):c)}))}
 async function sendMessage(question:string){const content=question.trim();if(!content||controllerRef.current)return;if(content.length>4000){setError('Question exceeds the maximum length.');return}setError(null);const id=store.active;const controller=new AbortController();controllerRef.current=controller;setIsLoading(true);const user:ChatMessage={id:crypto.randomUUID(),role:'user',content,createdAt:new Date().toISOString()};try{const response=await sendChatMessage({question:content,history:messages.slice(-12).map(m=>({role:m.role,content:m.content.slice(0,12000)})),debug:false},controller.signal);if(controllerRef.current!==controller)return;const assistant:ChatMessage={id:crypto.randomUUID(),role:'assistant',content:response.answer,createdAt:new Date().toISOString(),response};update(id,c=>({...c,title:c.messages.length?c.title:content.slice(0,65),messages:[...c.messages,user,assistant]}))}catch(e){if(controllerRef.current===controller&&!controller.signal.aborted)setError(e instanceof Error?e.message:'Request failed')}finally{if(controllerRef.current===controller){controllerRef.current=null;setIsLoading(false)}}}
 function clearChat(){if(controllerRef.current)return;const c=fresh();setStore(s=>({chats:[c,...s.chats],active:c.id}));setError(null)}
 function selectChat(id:string){if(controllerRef.current)return;setStore(s=>({...s,active:id}));setError(null)}
 function deleteChat(id:string){if(controllerRef.current)return;setStore(s=>{const chats=s.chats.filter(c=>c.id!==id);if(!chats.length)chats.push(fresh());return {chats,active:s.active===id?chats[0].id:s.active}});setError(null)}
 function renameChat(id:string,title:string){if(title.trim())update(id,c=>({...c,title:title.trim().slice(0,100)}))}
 function checkStorage(){try{localStorage.setItem(KEY,JSON.stringify(store));setStorageError(false)}catch{setStorageError(true)}}
 return {messages,isLoading,error,sendMessage,clearChat,chats:store.chats,active:store.active,selectChat,deleteChat,renameChat,storageError,checkStorage}
}
