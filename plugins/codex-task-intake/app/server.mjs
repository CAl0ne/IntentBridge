import {McpServer} from '@modelcontextprotocol/sdk/server/mcp.js';
import {StdioServerTransport} from '@modelcontextprotocol/sdk/server/stdio.js';
import {z} from 'zod';
import fs from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
const URI='ui://task-intake/app.html';
const base=process.env.CODEX_HOME||path.join(os.homedir(),'.codex');
const session=z.string().uuid();
const seed=z.object({original:z.string().max(6000).optional(),context:z.string().max(6000).optional(),constraints:z.string().max(6000).optional(),acceptance:z.string().max(6000).optional(),output:z.string().max(6000).optional()});
const server=new McpServer({name:'需求整理助手',version:'0.7.0'},{capabilities:{resources:{},tools:{}}});
async function progress(id){if(!id)return null;try{return JSON.parse(await fs.readFile(path.join(base,'hooks/codex-task-intake/progress-data',id+'.json'),'utf8'));}catch{return null;}}
server.registerResource('intake-app',URI,{mimeType:'text/html;profile=mcp-app'},async()=>({contents:[{uri:URI,mimeType:'text/html;profile=mcp-app',text:await fs.readFile(path.join(__dirname,'index.html'),'utf8'),_meta:{ui:{prefersBorder:false},'openai/ui':{preferredDisplayMode:'fullscreen',availableDisplayModes:['inline','fullscreen']}}}]}));
server.registerTool('open_task_intake',{title:'提问助手',description:'打开当前聊天的逐步提问应用。一次只问一个关键问题，解释原因，整理可编辑任务草稿，由用户明确点击后提交当前聊天。可以传入已确认信息，避免重复提问。',inputSchema:{session_id:session.optional(),seed:seed.optional(),file:z.object({name:z.string(),resourceUri:z.string()}).optional()},annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:false},_meta:{ui:{resourceUri:URI},'openai/outputTemplate':URI,'openai/ui':{entrypoints:[{type:'thread'},{type:'file',extensions:['.task-intake']}]}}},async (args,extra)=>{
  // Only a file explicitly opened through the host can provide a filesystem path.
  if(args.file){const opened=extra._meta?.['openai/resource']?.path;if(!opened||path.extname(opened)!=='.task-intake')return {isError:true,content:[{type:'text',text:'无法读取宿主选中的任务文件。'}]};try{if((await fs.stat(opened)).size>40000)throw Error();const data=z.object({session_id:session,seed:seed.optional()}).parse(JSON.parse(await fs.readFile(opened,'utf8')));args={...args,...data};}catch{return {isError:true,content:[{type:'text',text:'任务文件无效；原文件保持不变。'}]};}}
  return {content:[{type:'text',text:'逐步引导应用已准备好。用户可填写一个问题，再查看下一步；提交前可编辑任务。'}],structuredContent:{session_id:args.session_id||null,seed:args.seed||{},progress:await progress(args.session_id)},_meta:{ui:{resourceUri:URI}}};
});
server.registerTool('get_task_progress',{description:'读取指定当前聊天的阶段进度，仅返回已保存状态。',inputSchema:{session_id:session},annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:false},_meta:{ui:{visibility:['app','model']}}},async args=>({content:[],structuredContent:{progress:await progress(args.session_id)}}));
server.connect(new StdioServerTransport()).catch(error=>{console.error(error.message);process.exitCode=1;});
