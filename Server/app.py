import logging
import os
import uuid
from datetime import datetime
from flask import Flask, render_template, request, jsonify, Response, stream_with_context
from werkzeug.utils import secure_filename
from models import chat_model

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# 资料库目录路径
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')

def get_file_list():
    """获取 data 目录下的文件列表信息"""
    files = []
    if os.path.exists(DATA_DIR):
        for filename in os.listdir(DATA_DIR):
            filepath = os.path.join(DATA_DIR, filename)
            if os.path.isfile(filepath):
                stat = os.stat(filepath)
                size_bytes = stat.st_size
                # 格式化文件大小
                if size_bytes < 1024:
                    size_str = f"{size_bytes} B"
                elif size_bytes < 1024 * 1024:
                    size_str = f"{size_bytes / 1024:.1f} KB"
                else:
                    size_str = f"{size_bytes / (1024 * 1024):.2f} MB"
                
                mtime = datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M')
                
                files.append({
                    'name': filename,
                    'size': size_str,
                    'modified': mtime,
                    'path': f"/data/{filename}"  # 可后续添加下载功能
                })
    # 按修改时间倒序排列
    files.sort(key=lambda x: x['modified'], reverse=True)
    return files

@app.route('/')
def home():
    return render_template('home.html', active_page='home')

@app.route('/chat')
def chat_page():
    return render_template('chat.html', active_page='chat')

@app.route('/library')
def library_page():
    """渲染资料库页面"""
    files = get_file_list()
    return render_template('library.html', files=files, active_page='library')

@app.route('/chat/send', methods=['POST'])
def chat_send():
    try:
        data = request.get_json()
        if not data:
            return jsonify({"error": "无效的请求数据"}), 400

        user_message = data.get('message', '').strip()
        if not user_message:
            return jsonify({"error": "问题不能为空"}), 400

        logger.info(f"收到用户问题: {user_message}")
        result = chat_model.send_message(user_message)

        if 'error' in result:
            return jsonify(result), 503 if '服务' in result['error'] else 500
        else:
            return jsonify(result)

    except Exception as e:
        logger.error(f"处理请求时发生异常: {str(e)}")
        return jsonify({"error": "服务器内部错误"}), 500


@app.route('/chat/stream', methods=['POST'])
def chat_stream():
    """SSE 流式聊天接口，逐 token 透传 RAG 服务的响应。"""
    data = request.get_json()
    if not data:
        return jsonify({"error": "无效的请求数据"}), 400

    user_message = data.get('message', '').strip()
    if not user_message:
        return jsonify({"error": "问题不能为空"}), 400

    logger.info(f"流式请求: {user_message[:50]}...")

    def generate():
        yield from chat_model.send_message_stream(user_message)

    return Response(
        stream_with_context(generate()),
        mimetype='text/event-stream',
        headers={
            'X-Accel-Buffering': 'no',
            'Cache-Control': 'no-cache',
            'Connection': 'keep-alive',
        },
    )


# 允许上传的文件扩展名
ALLOWED_EXTENSIONS = {'pdf', 'txt', 'md', 'csv'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


@app.route('/upload', methods=['POST'])
def upload_file():
    """上传文件，保存到资料库并触发 RAG 灌库处理"""
    if 'file' not in request.files:
        return jsonify({"error": "未选择文件"}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "文件名为空"}), 400

    if not allowed_file(file.filename):
        return jsonify({"error": f"不支持的文件类型，支持: {', '.join(ALLOWED_EXTENSIONS)}"}), 400

    language = request.form.get('language', 'Chinese')
    force_ocr = request.form.get('force_ocr', 'false').lower() == 'true'

    # 保存到 Server/data/
    filename = secure_filename(file.filename)

    # 避免覆盖同名文件
    save_path = os.path.join(DATA_DIR, filename)
    if os.path.exists(save_path):
        name, ext = os.path.splitext(filename)
        filename = f"{name}_{uuid.uuid4().hex[:8]}{ext}"
        save_path = os.path.join(DATA_DIR, filename)

    try:
        file.save(save_path)
        logger.info(f"文件已保存到资料库: {save_path}")
    except Exception as e:
        logger.error(f"保存文件失败: {e}")
        return jsonify({"error": "文件保存失败"}), 500

    # 如果是 PDF，触发 RAG 灌库处理
    rag_result = None
    if filename.lower().endswith('.pdf'):
        try:
            rag_result = chat_model.upload_document(save_path, language=language, force_ocr=force_ocr)
            logger.info(f"RAG 处理结果: {rag_result}")
        except Exception as e:
            logger.error(f"RAG 处理失败: {e}")
            rag_result = {"error": f"RAG 处理失败: {str(e)}"}

    return jsonify({
        "message": "文件上传成功",
        "filename": filename,
        "rag_processing": rag_result
    })


@app.route('/delete', methods=['POST'])
def delete_file():
    """删除资料库中的文件"""
    data = request.get_json()
    if not data or 'filename' not in data:
        return jsonify({"error": "缺少文件名参数"}), 400

    filename = data['filename']
    # 安全检查：防止路径穿越
    if '..' in filename or '/' in filename or '\\' in filename:
        return jsonify({"error": "非法的文件名"}), 400

    filepath = os.path.join(DATA_DIR, filename)
    if not os.path.exists(filepath):
        return jsonify({"error": f"文件 '{filename}' 不存在"}), 404

    try:
        os.remove(filepath)
        logger.info(f"文件已删除: {filepath}")
        return jsonify({"message": "删除成功", "filename": filename})
    except Exception as e:
        logger.error(f"删除文件失败: {e}")
        return jsonify({"error": f"文件删除失败: {str(e)}"}), 500


if __name__ == '__main__':
    # 确保 data 目录存在
    os.makedirs(DATA_DIR, exist_ok=True)
    app.run(host='0.0.0.0', port=5000, debug=True)