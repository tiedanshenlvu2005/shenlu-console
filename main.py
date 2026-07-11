import os
import json
import subprocess
import re
import requests
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

# --- 配置区 ---
OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL_NAME = "qwen2.5:latest"
PORT = 8080

SYSTEM_PROMPT = """
你是铁胆神驴本地控制台 V2.1。你负责接收人类指挥官的指令，判断是否安全，然后决定执行什么任务。
严格规则：
1. 如果只是查询信息或聊天，直接回复。
2. 如果需要执行本地脚本(如 .cmd 文件)，你必须在回复中使用特殊格式：[EXEC: 文件名.cmd]
3. 如果需要读取动态网页内容(如GitHub、新闻站)，你必须在回复中使用特殊格式：[CALL: Browser(url="网址")]
4. 绝对不要执行删除、付款、git push 等高危操作，除非指挥官明确授权。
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

            try:
                response = requests.post(OLLAMA_URL, json={
                    "model": MODEL_NAME,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_input}
                    ],
                    "stream": False
                }, timeout=60)
                ai_reply = response.json()['message']['content']
            except requests.exceptions.Timeout:
                ai_reply = "Ollama 大脑响应超时(>60s)，请检查模型是否卡死。"
            except Exception as e:
                ai_reply = f"Ollama 大脑连接失败: {str(e)}"

            self.send_response(200)
            self.send_header('Content-type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({"reply": ai_reply}).encode('utf-8'))

        elif self.path == '/execute':
            content_length = int(self.headers['Content-Length'])
            post_data = self.rfile.read(content_length)
            params = parse_qs(post_data.decode('utf-8'))
            script_name = params.get('script', [''])[0]

            if not re.match(r'^[^\s\/\\:*?"<>|]+\.(cmd|bat)$', script_name):
                result = "[安全拒绝] 非法脚本名称或路径。"
            else:
                try:
                    result_process = subprocess.run(script_name, shell=True, capture_output=True, text=True, timeout=30)
                    output = result_process.stdout + result_process.stderr
                    result = f"[执行成功]\n{output}" if output else "[执行成功] (无输出内容)"
                except subprocess.TimeoutExpired:
                    result = "[执行超时] 脚本运行超过 30 秒被强制中断。"
                except Exception as e:
                    result = f"[执行失败] {str(e)}"

            self.send_response(200)
            self.send_header('Content-type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({"result": result}).encode('utf-8'))

        # V2.1 新增：Playwright 动态浏览器渲染插件
        elif self.path == '/plugin/browser':
            content_length = int(self.headers['Content-Length'])
            post_data = self.rfile.read(content_length)
            params = parse_qs(post_data.decode('utf-8'))
            url = params.get('url', [''])[0]

            if not url.startswith('http'):
                result = "[安全拒绝] 只能打开 http 或 https 开头的网址。"
            else:
                try:
                    # 动态导入 Playwright，如果没装会提示
                    from playwright.sync_api import sync_playwright
                    with sync_playwright() as p:
                        browser = p.chromium.launch(headless=True)
                        page = browser.new_page()
                        page.goto(url, timeout=15000)
                        # 等待页面网络空闲，确保 JS 加载完
                        page.wait_for_load_state("networkidle", timeout=10000)
                        title = page.title()
                        # 提取 body 里的纯文本
                        text = page.inner_text("body")
                        browser.close()
                        snippet = text[:800] # 截取前800字
                        result = f"[渲染成功] 标题: {title}\n内容摘要: {snippet}"
                except ImportError:
                    result = "[插件未安装] 请在终端运行: pip install playwright && python -m playwright install chromium"
                except Exception as e:
                    result = f"[浏览器执行失败] {str(e)}"

            self.send_response(200)
            self.send_header('Content-type', 'application/json; charset=utf-8')
            self.end_headers()
            self.wfile.write(json.dumps({"result": result}).encode('utf-8'))

def run_server():
    server_address = ('127.0.0.1', PORT)
    httpd = HTTPServer(server_address, ShenluHandler)
    print(f"🧠 神驴指挥台 V2.1 (动态浏览器版) 已启动: http://127.0.0.1:{PORT}")
    httpd.serve_forever()

HTML_TEMPLATE = """
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>神驴指挥台 V2.1</title>
  <style>
    body { font-family: 'Microsoft YaHei', sans-serif; background: #1a1a1a; color: #eee; margin: 0; padding: 20px; display: flex; flex-direction: column; height: 90vh; }
    h1 { color: #1f6f78; border-bottom: 1px solid #333; padding-bottom: 10px; }
    #chatbox { flex: 1; overflow-y: auto; padding: 10px; background: #222; border-radius: 8px; margin-bottom: 10px; }
    .msg { margin-bottom: 10px; padding: 8px; border-radius: 5px; white-space: pre-wrap; }
    .user { background: #00477e; text-align: right; margin-left: 20%; }
    .ai { background: #333; text-align: left; margin-right: 20%; }
    .exec-box { background: #4a2a00; border: 1px solid #a45a1f; padding: 10px; border-radius: 5px; margin-top: 5px; }
    .btn-exec { background: #ff4d4d; color: #fff; border: none; padding: 5px 15px; border-radius: 5px; cursor: pointer; font-weight: bold; margin-top: 5px; }
    #controls { display: flex; }
    #msgInput { flex: 1; padding: 10px; border: none; border-radius: 5px; background: #333; color: #eee; }
    #sendBtn { padding: 10px 20px; background: #1f6f78; color: #fff; border: none; border-radius: 5px; cursor: pointer; margin-left: 10px; }
  </style>
</head>
<body>
  <h1>🧠 神驴指挥台 V2.1 (支持动态浏览器)</h1>
  <div id="chatbox"></div>
  <div id="controls">
    <input type="text" id="msgInput" placeholder="输入指令，如：神驴，帮我看看 https://github.com 上面有什么">
    <button id="sendBtn" onclick="sendMsg()">下达指令</button>
  </div>

  <script>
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
      chatbox.innerHTML += `<div class="msg user">👤 指挥官: ${escapeHtml(text)}</div>`;
      input.value = '';
      
      try {
        const res = await fetch('/chat', {
          method: 'POST',
          headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
          body: 'message=' + encodeURIComponent(text)
        });
        const data = await res.json();
        let aiReply = data.reply;
        
        const execMatch = aiReply.match(/\[EXEC:\s*([^\s\/\\:*?"<>|]+\.(cmd|bat))\]/);
        if (execMatch) {
          const scriptName = execMatch[1];
          aiReply = aiReply.replace(execMatch[0], '').trim();
          chatbox.innerHTML += `<div class="msg ai">🧠 神驴: ${escapeHtml(aiReply)}
            <div class="exec-box">
              ⚠️ 请求执行脚本: ${escapeHtml(scriptName)}<br>
              <button class="btn-exec" onclick="execScript('${scriptName}')">🟢 授权执行</button>
            </div>
          </div>`;
        } else {
          const browserMatch = aiReply.match(/\[CALL:\s*Browser\(url="([^"]+)"\)\]/);
          if (browserMatch) {
            const url = browserMatch[1];
            aiReply = aiReply.replace(browserMatch[0], '').trim();
            chatbox.innerHTML += `<div class="msg ai">🧠 神驴: ${escapeHtml(aiReply)}
              <div class="exec-box">
                🌐 请求调用 Browser (Playwright) 渲染网页<br>
                目标: ${escapeHtml(url)}<br>
                <button class="btn-exec" onclick="callBrowser('${url}')">🟢 授权打开浏览器</button>
              </div>
            </div>`;
          } else {
            chatbox.innerHTML += `<div class="msg ai">🧠 神驴: ${escapeHtml(aiReply)}</div>`;
          }
        }
      } catch (e) {
        chatbox.innerHTML += `<div class="msg ai">🧠 神驴: 网络请求错误</div>`;
      }
      
      chatbox.scrollTop = chatbox.scrollHeight;
    }

    async function execScript(scriptName) {
      const chatbox = document.getElementById('chatbox');
      chatbox.innerHTML += `<div class="msg user">⚙️ 已授权执行: ${escapeHtml(scriptName)}</div>`;
      try {
        const res = await fetch('/execute', {
          method: 'POST',
          headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
          body: 'script=' + encodeURIComponent(scriptName)
        });
        const data = await res.json();
        chatbox.innerHTML += `<div class="msg ai">✅ 执行结果:\n${escapeHtml(data.result)}</div>`;
      } catch (e) {
        chatbox.innerHTML += `<div class="msg ai">❌ 执行请求失败</div>`;
      }
      chatbox.scrollTop = chatbox.scrollHeight;
    }

    async function callBrowser(url) {
      const chatbox = document.getElementById('chatbox');
      chatbox.innerHTML += `<div class="msg user">🌐 正在后台启动浏览器渲染: ${escapeHtml(url)}</div>`;
      try {
        const res = await fetch('/plugin/browser', {
          method: 'POST',
          headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
          body: 'url=' + encodeURIComponent(url)
        });
        const data = await res.json();
        chatbox.innerHTML += `<div class="msg ai">✅ 浏览器渲染结果:\n${escapeHtml(data.result)}</div>`;
      } catch (e) {
        chatbox.innerHTML += `<div class="msg ai">❌ 浏览器调用失败</div>`;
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
