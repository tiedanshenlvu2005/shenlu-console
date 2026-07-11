import os
import json
import subprocess
import threading
import html
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs
import requests

# --- 配置区 ---
OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL_NAME = "deepseek-coder"  # 或者 qwen2.5
PORT = 8080

# 系统提示词 (植入铁胆神驴主规则)
SYSTEM_PROMPT = """
你是铁胆神驴本地控制台。你负责接收人类指挥官的指令，判断是否安全，然后决定执行什么任务。
严格规则：
1. 如果只是查询信息或聊天，直接回复。
2. 如果需要执行本地脚本(如 .cmd 文件)，你必须在回复中使用特殊格式：[EXEC: 文件名.cmd]
3. 绝对不要执行删除、付款、git push 等高危操作，除非指挥官明确授权。
"""

class ShenluHandler(BaseHTTPRequestHandler):
    def _send_html(self, html_content):
        self.send_response(200)
        self.send_header('Content-type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(html_content.encode('utf-8'))

    def do_GET(self):
        if self.path == '/':
            self._send_html(HTML_TEMPLATE)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if self.path == '/chat':
            content_length = int(self.headers['Content-Length'])
            post_data = self.rfile.read(content_length)
            params = parse_qs(post_data.decode('utf-8'))
            user_input = params.get('message', [''])[0]

            # 1. 把指令发给本地大脑 Ollama (增加超时防卡死)
            try:
                response = requests.post(OLLAMA_URL, json={
                    "model": MODEL_NAME,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_input}
                    ],
                    "stream": False
                }, timeout=60) # 60秒超时
                ai_reply = response.json()['message']['content']
            except requests.exceptions.Timeout:
                ai_reply = "Ollama 大脑响应超时(>60s)，请检查模型是否卡死。"
            except Exception as e:
                ai_reply = f"Ollama 大脑连接失败: {str(e)}"

            # 2. 解析大脑的指令，拦截危险操作 (门控层)
            execution_result = ""
            if "[EXEC:" in ai_reply:
                import re
                # 限制只匹配 .cmd 和 .bat 结尾的安全脚本，防注入
                match = re.search(r'\[EXEC:\s*([a-zA-Z0-9_\-\.]+\.(cmd|bat))\]', ai_reply)
                if match:
                    script_name = match.group(1).strip()
                    execution_result = f"\n\n[门控系统] 检测到安全执行指令: {script_name}。需要指挥官在终端确认后手动执行。"
                else:
                    execution_result = "\n\n[门控拦截] 检测到非法或危险的执行指令，已被系统拦截。"
            
            self.send_response(200)
            self.send_header('Content-type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({"reply": ai_reply + execution_result}).encode('utf-8'))

def run_server():
    # 修复局域网暴露漏洞：强制绑定 127.0.0.1，只允许本机访问
    server_address = ('127.0.0.1', PORT)
    httpd = HTTPServer(server_address, ShenluHandler)
    print(f"🧠 神驴指挥台已启动(安全模式): http://127.0.0.1:{PORT}")
    httpd.serve_forever()

# --- 前端界面 (内嵌，修复XSS) ---
HTML_TEMPLATE = """
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>神驴指挥台</title>
  <style>
    body { font-family: 'Microsoft YaHei', sans-serif; background: #1a1a1a; color: #eee; margin: 0; padding: 20px; display: flex; flex-direction: column; height: 90vh; }
    h1 { color: #1f6f78; border-bottom: 1px solid #333; padding-bottom: 10px; }
    #chatbox { flex: 1; overflow-y: auto; padding: 10px; background: #222; border-radius: 8px; margin-bottom: 10px; }
    .msg { margin-bottom: 10px; padding: 8px; border-radius: 5px; white-space: pre-wrap; }
    .user { background: #00477e; text-align: right; margin-left: 20%; }
    .ai { background: #333; text-align: left; margin-right: 20%; }
    #controls { display: flex; }
    #msgInput { flex: 1; padding: 10px; border: none; border-radius: 5px; background: #333; color: #eee; }
    #sendBtn { padding: 10px 20px; background: #1f6f78; color: #fff; border: none; border-radius: 5px; cursor: pointer; margin-left: 10px; }
  </style>
</head>
<body>
  <h1>🧠 神驴指挥台 V1.0.1 (安全加固版)</h1>
  <div id="chatbox"></div>
  <div id="controls">
    <input type="text" id="msgInput" placeholder="输入指令，如：神驴，帮我检查桌面文件状态">
    <button id="sendBtn" onclick="sendMsg()">下达指令</button>
  </div>

  <script>
    // 修复 XSS 漏洞：对插入的内容进行转义
    function escapeHtml(text) {
      const div = document.createElement('div');
      div.textContent = text;
      return div.innerHTML;
    }

    async function sendMsg() {
      const input = document.getElementById('msgInput');
      const text = input.value;
      if (!text) return;
      
      const chatbox = document.getElementById('chatbox');
      // 使用 escapeHtml 防止注入
      chatbox.innerHTML += `<div class="msg user">👤 指挥官: ${escapeHtml(text)}</div>`;
      input.value = '';
      
      try {
        const res = await fetch('/chat', {
          method: 'POST',
          headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
          body: 'message=' + encodeURIComponent(text)
        });
        const data = await res.json();
        chatbox.innerHTML += `<div class="msg ai">🧠 神驴: ${escapeHtml(data.reply)}</div>`;
      } catch (e) {
        chatbox.innerHTML += `<div class="msg ai">🧠 神驴: 网络请求错误</div>`;
      }
      
      chatbox.scrollTop = chatbox.scrollHeight;
    }
    
    document.getElementById('msgInput').addEventListener('keypress', e => {
      if (e.key === 'Enter') sendMsg();
    });
  </script>
</body>
</html>
"""

if __name__ == "__main__":
    run_server()
