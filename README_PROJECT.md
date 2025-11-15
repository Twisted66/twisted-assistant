# Twisted's Assistant

A sophisticated YouTube assistant web application with voice commands, bulk downloads, and real-time progress tracking.

## Features

- 🎤 Voice Commands (Chrome/Edge compatible)
- 📁 Bulk File Upload (TXT, JSON, CSV)
- 📊 Real-time Progress Tracking
- ⚡ Multiple Concurrent Downloads
- 🎵 Individual Song Downloads
- 🧛‍♂️ Vampire-themed UI with dark aesthetics

## Installation

1. Install Python dependencies:
```bash
pip install -r requirements.txt
```

2. Install yt-dlp for YouTube downloads:
```bash
pip install yt-dlp
```

3. Run the application:
```bash
python ultimate_web_assistant.py
```

4. Open http://localhost:5000 in your browser

## Configuration

Optional: Set up Gemini API for enhanced command parsing:
- Create a `.env` file with `GEMINI_API_KEY=your_key_here`

## Project Structure

```
├── ultimate_web_assistant.py  # Main Flask application
├── requirements.txt           # Python dependencies
├── templates/
│   └── ultimate_index.html    # Frontend interface
├── static/
│   └── VORTEX.png            # Application logo
├── downloads/                # Downloaded files (auto-created)
└── uploads/                  # Temporary upload storage (auto-created)
```

## Usage

- **Voice Commands**: Click the vampire teeth icon and speak your request
- **Text Commands**: Type commands like "download [song name] mp3"
- **Bulk Upload**: Upload files with multiple song requests (one per line)

## Browser Compatibility

- Voice commands work best in Chrome and Edge
- All other features work in modern browsers

## Developer

Twisted Assistant - Built with Flask, Glassmorphism UI, and YouTube API integration.