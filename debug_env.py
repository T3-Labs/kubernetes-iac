import os
key = os.getenv('SSH_PRIVATE_KEY', '')
print(f"SSH_PRIVATE_KEY length: {len(key)}")
print(f"Starts with: {key[:20]!r}")
print(f"Contains 'PRIVATE KEY': {'PRIVATE KEY' in key}")
