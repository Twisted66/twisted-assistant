#!/usr/bin/env python3
"""
Ultimate YouTube Assistant with Bulk Downloads and Progress Tracking
"""

from flask import Flask, render_template, request, jsonify, send_from_directory
from flask_cors import CORS
import os
import subprocess
import json
import re
import google.generativeai as genai
from dotenv import load_dotenv
import requests
import threading
import time
from datetime import datetime
import base64
import tempfile
import queue
import uuid

# Load environment variables
load_dotenv()

app = Flask(__name__)
CORS(app)

class DownloadManager:
    def __init__(self):
        self.active_downloads = {}
        self.download_queue = queue.Queue()
        self.max_concurrent = 3
        self.worker_threads = []

    def add_download(self, download_id, song_name, url, format_type):
        """Add a download to the queue"""
        download_info = {
            'id': download_id,
            'song_name': song_name,
            'url': url,
            'format': format_type,
            'status': 'queued',
            'progress': 0,
            'speed': '0 KB/s',
            'eta': '--',
            'file_size': 'Unknown',
            'error': None,
            'start_time': time.time(),
            'file_path': None
        }

        self.active_downloads[download_id] = download_info
        self.download_queue.put(download_id)

        # Start worker if needed
        if len(self.worker_threads) < self.max_concurrent:
            self.start_worker()

        return download_info

    def start_worker(self):
        """Start a download worker thread"""
        def worker():
            while True:
                try:
                    download_id = self.download_queue.get(timeout=1)
                    self.process_download(download_id)
                    self.download_queue.task_done()
                except queue.Empty:
                    continue
                except Exception as e:
                    print(f"Worker error: {e}")

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        self.worker_threads.append(thread)

    def process_download(self, download_id):
        """Process a single download with progress tracking"""
        download_info = self.active_downloads.get(download_id)
        if not download_info:
            return

        download_info['status'] = 'downloading'
        download_info['start_time'] = time.time()

        try:
            # Custom yt-dlp with progress callback
            cmd = [
                'yt-dlp',
                '--extract-audio',
                '--audio-format', download_info['format'],
                '--output', f'downloads/%(title)s.%(ext)s',
                '--newline',
                '--no-progress',
                download_info['url']
            ]

            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                universal_newlines=True
            )

            # Parse progress from output
            for line in process.stdout:
                self.parse_progress_line(download_id, line)

            process.wait()

            if process.returncode == 0:
                # Find downloaded file
                download_info['status'] = 'completed'
                download_info['progress'] = 100
                self.find_downloaded_file(download_id)
            else:
                download_info['status'] = 'failed'
                download_info['error'] = 'Download failed'

        except Exception as e:
            download_info['status'] = 'failed'
            download_info['error'] = str(e)

    def parse_progress_line(self, download_id, line):
        """Parse yt-dlp progress output"""
        download_info = self.active_downloads.get(download_id)
        if not download_info:
            return

        # Parse progress percentage
        if '%' in line:
            try:
                # Extract percentage
                progress_match = re.search(r'(\d+\.?\d*)%', line)
                if progress_match:
                    download_info['progress'] = float(progress_match.group(1))

                # Extract file size
                size_match = re.search(r'(\d+\.?\d*)([KMGT]?iB)', line)
                if size_match:
                    download_info['file_size'] = f"{size_match.group(1)} {size_match.group(2)}"

                # Extract speed
                speed_match = re.search(r'(\d+\.?\d*)([KMGT]?iB/s)', line)
                if speed_match:
                    download_info['speed'] = f"{speed_match.group(1)} {speed_match.group(2)}"

                # Extract ETA
                eta_match = re.search(r'ETA (\d+:\d+)', line)
                if eta_match:
                    download_info['eta'] = eta_match.group(1)

            except (ValueError, AttributeError):
                pass

    def find_downloaded_file(self, download_id):
        """Find the downloaded file for a completed download"""
        download_info = self.active_downloads.get(download_id)
        if not download_info:
            return

        try:
            download_dir = 'downloads'
            if os.path.exists(download_dir):
                # Look for files modified after start time
                files = []
                for file in os.listdir(download_dir):
                    if file.endswith(('.mp3', '.mp4', '.wav')):
                        file_path = os.path.join(download_dir, file)
                        file_time = os.path.getctime(file_path)
                        if file_time >= download_info['start_time']:
                            files.append((file_path, file_time))

                if files:
                    # Get the most recent file
                    latest_file = max(files, key=lambda x: x[1])[0]
                    download_info['file_path'] = os.path.basename(latest_file)
        except Exception as e:
            print(f"Error finding downloaded file: {e}")

    def get_all_downloads(self):
        """Get status of all downloads"""
        return list(self.active_downloads.values())

    def remove_download(self, download_id):
        """Remove a download from tracking"""
        if download_id in self.active_downloads:
            del self.active_downloads[download_id]

class UltimateYouTubeAssistant:
    def __init__(self):
        # Initialize download manager
        self.download_manager = DownloadManager()

        # Initialize Gemini
        self.setup_gemini()

        # Configure yt-dlp options
        self.ydl_opts = {
            'format': 'bestaudio/best',
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }],
            'outtmpl': 'downloads/%(title)s.%(ext)s',
        }

        # Create directories
        os.makedirs('downloads', exist_ok=True)
        os.makedirs('static', exist_ok=True)
        os.makedirs('uploads', exist_ok=True)

    def setup_gemini(self):
        """Initialize Gemini AI"""
        api_key = os.getenv('GEMINI_API_KEY')
        if not api_key:
            print("Warning: GEMINI_API_KEY not set. Using fallback parsing.")
            self.model = None
        else:
            try:
                genai.configure(api_key=api_key)
                self.model = genai.GenerativeModel('gemini-pro')
            except Exception as e:
                print(f"Warning: Could not initialize Gemini: {e}")
                self.model = None

    def process_command(self, command):
        """Process user command using Gemini AI or fallback parsing"""
        if self.model:
            try:
                prompt = f"""
                Analyze the following user command and extract:
                1. The song/video name
                2. The desired action (download, convert, etc.)
                3. The desired format (mp3, mp4, etc.)

                Command: "{command}"

                Return response in JSON format:
                {{
                    "song_name": "extracted song name",
                    "action": "download",
                    "format": "mp3",
                    "confidence": 0.9
                }}
                """

                response = self.model.generate_content(prompt)
                response_text = response.text.strip()

                # Extract JSON from response
                json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
                if json_match:
                    return json.loads(json_match.group())

            except Exception as e:
                print(f"Error with Gemini, using fallback: {e}")

        # Fallback parsing
        return self.fallback_parsing(command)

    def fallback_parsing(self, command):
        """Simple fallback command parsing"""
        command_lower = command.lower()

        # Extract format
        format_type = 'mp3'
        if 'mp4' in command_lower:
            format_type = 'mp4'
        elif 'wav' in command_lower:
            format_type = 'wav'

        # Extract action (default is download)
        action = 'download'

        # Remove action and format words to get song name
        song_name = command_lower
        song_name = song_name.replace('download', '')
        song_name = song_name.replace('convert', '')
        song_name = song_name.replace('mp3', '')
        song_name = song_name.replace('mp4', '')
        song_name = song_name.replace('wav', '')
        song_name = song_name.strip()

        return {
            "song_name": song_name,
            "action": action,
            "format": format_type,
            "confidence": 0.6
        }

    def search_youtube(self, query):
        """Search YouTube and return the first video URL"""
        try:
            search_url = f"https://www.youtube.com/results?search_query={query.replace(' ', '+')}"
            response = requests.get(search_url)

            # Extract video ID using regex
            video_ids = re.findall(r'watch\?v=(\S{11})', response.text)
            if video_ids:
                return f"https://www.youtube.com/watch?v={video_ids[0]}"
            return None
        except Exception as e:
            print(f"Error searching YouTube: {e}")
            return None

    def start_download(self, song_name, url, format_type='mp3'):
        """Start a download with progress tracking"""
        download_id = str(uuid.uuid4())
        return self.download_manager.add_download(download_id, song_name, url, format_type)

    def process_batch_file(self, file_path):
        """Process uploaded file with multiple song requests"""
        try:
            commands = []

            with open(file_path, 'r', encoding='utf-8') as file:
                content = file.read().strip()

                # Try to parse as JSON first
                try:
                    data = json.loads(content)
                    if isinstance(data, list):
                        commands = [str(item) for item in data]
                    elif isinstance(data, dict) and 'songs' in data:
                        commands = [str(item) for item in data['songs']]
                    else:
                        commands = [content]
                except json.JSONDecodeError:
                    # Parse as plain text (one command per line)
                    commands = [line.strip() for line in content.split('\n') if line.strip()]

            # Process each command and start downloads
            results = []
            for command in commands:
                if command:
                    parsed = self.process_command(command)
                    youtube_url = self.search_youtube(parsed.get('song_name', ''))

                    if youtube_url:
                        download_info = self.start_download(
                            parsed.get('song_name', ''),
                            youtube_url,
                            parsed.get('format', 'mp3')
                        )
                        results.append({
                            'original_command': command,
                            'parsed': parsed,
                            'youtube_url': youtube_url,
                            'download_id': download_info['id'],
                            'status': 'queued'
                        })
                    else:
                        results.append({
                            'original_command': command,
                            'parsed': parsed,
                            'youtube_url': None,
                            'download_id': None,
                            'status': 'not_found'
                        })

            return results

        except Exception as e:
            print(f"Error processing batch file: {e}")
            return []

# Initialize assistant
assistant = UltimateYouTubeAssistant()

@app.route('/')
def index():
    """Serve the main chat interface"""
    return render_template('ultimate_index.html')

@app.route('/api/chat', methods=['POST'])
def chat():
    """Handle chat messages"""
    try:
        data = request.json
        user_message = data.get('message', '').strip()

        if not user_message:
            return jsonify({'error': 'Empty message'}), 400

        # Process command
        parsed_command = assistant.process_command(user_message)
        song_name = parsed_command.get('song_name', '')
        format_type = parsed_command.get('format', 'mp3')

        # Check for special commands
        if user_message.lower() in ['help', 'hi', 'hello']:
            return jsonify({
                'response': 'Hello! I\'m your YouTube Assistant with:\n• Individual downloads\n• Bulk file uploads\n• Real-time progress tracking\n• Voice commands',
                'type': 'help'
            })

        if user_message.lower() == 'list downloads':
            downloads = []
            download_dir = 'downloads'
            if os.path.exists(download_dir):
                files = os.listdir(download_dir)
                for file in files:
                    file_path = os.path.join(download_dir, file)
                    size = os.path.getsize(file_path) / (1024 * 1024)  # Convert to MB
                    downloads.append({
                        'name': file,
                        'size': f"{size:.1f} MB",
                        'url': f"/downloads/{file}"
                    })

            return jsonify({
                'response': f"Found {len(downloads)} downloaded files:",
                'downloads': downloads,
                'type': 'downloads'
            })

        if not song_name:
            return jsonify({
                'response': 'I couldn\'t identify the song name. Please try again with a clearer request like "download [song name] mp3".',
                'type': 'error'
            })

        # Search YouTube
        youtube_url = assistant.search_youtube(song_name)

        if not youtube_url:
            return jsonify({
                'response': f'Sorry, I couldn\'t find "{song_name}" on YouTube.',
                'type': 'error'
            })

        # Start download with progress tracking
        download_info = assistant.start_download(song_name, youtube_url, format_type)

        return jsonify({
            'response': f'🎵 Started downloading "{song_name}" as {format_type.upper()}!',
            'youtube_url': youtube_url,
            'type': 'success',
            'song_name': song_name,
            'format': format_type,
            'download_id': download_info['id']
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/upload', methods=['POST'])
def upload_file():
    """Handle file upload with song list"""
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No file provided'}), 400

        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400

        # Save uploaded file
        filename = f"batch_{int(time.time())}_{file.filename}"
        filepath = os.path.join('uploads', filename)
        file.save(filepath)

        # Process batch file and start downloads
        results = assistant.process_batch_file(filepath)

        # Clean up uploaded file
        os.remove(filepath)

        successful_downloads = [r for r in results if r['youtube_url']]
        failed_downloads = [r for r in results if not r['youtube_url']]

        return jsonify({
            'response': f'📁 Processed {len(results)} commands from {file.filename}\n✅ Started {len(successful_downloads)} downloads\n❌ {len(failed_downloads)} not found',
            'results': results[:10],  # Show first 10 results
            'total_processed': len(results),
            'downloads_started': len(successful_downloads),
            'type': 'batch'
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/downloads/progress')
def get_download_progress():
    """Get progress of all active downloads"""
    try:
        downloads = assistant.download_manager.get_all_downloads()
        return jsonify({'downloads': downloads})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/downloads')
def list_downloads():
    """List all completed downloads"""
    try:
        downloads = []
        download_dir = 'downloads'
        if os.path.exists(download_dir):
            files = os.listdir(download_dir)
            for file in files:
                if file.endswith(('.mp3', '.mp4', '.wav')):
                    file_path = os.path.join(download_dir, file)
                    size = os.path.getsize(file_path) / (1024 * 1024)  # Convert to MB
                    downloads.append({
                        'name': file,
                        'size': f"{size:.1f} MB",
                        'url': f"/downloads/{file}"
                    })

        return jsonify({'downloads': downloads})

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/downloads/<filename>')
def download_file(filename):
    """Serve downloaded files"""
    try:
        return send_from_directory('downloads', filename, as_attachment=True)
    except Exception as e:
        return jsonify({'error': 'File not found'}), 404

@app.route('/static/<path:filename>')
def static_files(filename):
    """Serve static files"""
    return send_from_directory('static', filename)

@app.route('/api/status')
def status():
    """Get system status"""
    active_downloads = len([d for d in assistant.download_manager.get_all_downloads()
                           if d['status'] in ['queued', 'downloading']])

    return jsonify({
        'status': 'online',
        'gemini_active': assistant.model is not None,
        'download_count': len(os.listdir('downloads')) if os.path.exists('downloads') else 0,
        'active_downloads': active_downloads,
        'queue_length': assistant.download_manager.download_queue.qsize()
    })

# For local development
if __name__ == '__main__':
    print("Starting Ultimate YouTube Assistant with Bulk Downloads & Progress Tracking")
    print("Open http://localhost:5000 in your browser")
    print("Features: Bulk Downloads, Real-time Progress, Voice Commands, File Upload")

    app.run(debug=True, host='0.0.0.0', port=5000)

# For Vercel serverless deployment
else:
    # Export app for Vercel
    def handler(event, context):
        return app(event, context)

    app.handler = handler