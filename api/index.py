import os
import sys
from ultimate_web_assistant import app
from flask import request, jsonify
import json

# Add the parent directory to Python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Vercel serverless function handler
def handler(req):
    """
    Vercel serverless function handler
    """
    try:
        # Extract request information from Vercel's format
        method = req.get('method', 'GET')
        path = req.get('path', '/')
        headers = req.get('headers', {})
        body = req.get('body', '')
        query_string = req.get('query', '')

        # Create a WSGI environ dict
        environ = {
            'REQUEST_METHOD': method,
            'PATH_INFO': path,
            'QUERY_STRING': query_string,
            'SERVER_NAME': 'localhost',
            'SERVER_PORT': '80',
            'wsgi.version': (1, 0),
            'wsgi.url_scheme': 'https',
            'wsgi.input': type('Input', (), {'read': lambda: body.encode() if body else b''})(),
            'wsgi.errors': sys.stderr,
            'wsgi.multithread': False,
            'wsgi.multiprocess': False,
            'wsgi.run_once': False,
        }

        # Add headers
        for key, value in headers.items():
            key = key.upper().replace('-', '_')
            if key not in ['CONTENT_TYPE', 'CONTENT_LENGTH']:
                key = f'HTTP_{key}'
            environ[key] = value

        # Start response
        def start_response(status, response_headers, exc_info=None):
            # Store response data for return
            handler.response_status = status
            handler.response_headers = dict(response_headers)

        # Call the Flask app
        response_data = app(environ, start_response)

        return {
            'statusCode': int(handler.response_status.split()[0]),
            'headers': handler.response_headers,
            'body': ''.join(response_data.decode() if isinstance(response_data, bytes) else response_data)
        }

    except Exception as e:
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({'error': str(e)})
        }

# Initialize response storage
handler.response_status = '200 OK'
handler.response_headers = {}

# Export for Vercel
app.handler = handler