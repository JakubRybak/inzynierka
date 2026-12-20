"""Build Vertex requests and decode completed model responses."""
import base64
import json
from pathlib import Path


def request_body(prompt, max_output_tokens):
    parts = []
    for part in prompt['parts']:
        if 'text' in part:
            parts.append(part)
            continue
        path = Path(part['local_image_path'])
        content = path.read_bytes()
        mime = 'image/jpeg' if path.suffix.lower() in {'.jpg', '.jpeg'} else 'image/png'
        parts.append({'inlineData': {'mimeType': mime, 'data': base64.b64encode(content).decode()}})
    return {'systemInstruction': {'parts': [{'text': prompt['system_instruction']}]},
            'contents': [{'role': 'user', 'parts': parts}],
            'generationConfig': {**prompt['generation_config'], 'maxOutputTokens': max_output_tokens}}


def parse_response(data):
    candidate = data['candidates'][0]
    if candidate.get('finishReason') != 'STOP':
        raise ValueError(f'Incomplete output: {candidate.get("finishReason")}')
    text = ''.join(p.get('text', '') for p in candidate['content']['parts'] if not p.get('thought'))
    return json.loads(text)
