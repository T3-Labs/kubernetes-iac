import os
import sys
import paramiko
import io

def verify_ssh():
    print("--- SSH Connection Verification ---\n")
    
    # 1. Load Configurations
    server_ip = os.getenv("SERVER_IP")
    ssh_user = os.getenv("SSH_USER")
    ssh_private_key = os.getenv("SSH_PRIVATE_KEY")
    ssh_passphrase = os.getenv("SSH_PASSPHRASE")

    # missing checks
    missing = []
    if not server_ip: missing.append("SERVER_IP")
    if not ssh_user: missing.append("SSH_USER")
    if not ssh_private_key: missing.append("SSH_PRIVATE_KEY")
    
    if missing:
        print(f"❌ Missing Environment Variables: {', '.join(missing)}")
        sys.exit(1)

    print(f"Checking connection to:")
    print(f"  Host: {server_ip}")
    print(f"  User: {ssh_user}")
    print(f"  Key Provided: {'Yes' if ssh_private_key else 'No'}")
    print(f"  Passphrase Provided: {'Yes' if ssh_passphrase else 'No'}")

    # 2. Prepare Code
    try:
        # Normalize key format if it's a one-liner or problematic
        key_file_obj = io.StringIO(ssh_private_key)
        
        # Try loading as RSA, then Ed25519, etc.
        # Paramiko needs the specific PKey type usually, but we can try PKey.from_private_key
        # which isn't standard in older paramikos. 
        # Safest is to try RSAKey then others.
        
        pkey = None
        errors = []
        
        # Helper to try loading key
        def try_load(cls, name):
            key_file_obj.seek(0)
            try:
                return cls.from_private_key(key_file_obj, password=ssh_passphrase)
            except Exception as e:
                return e

        # Try RSA
        res = try_load(paramiko.RSAKey, "RSA")
        if isinstance(res, paramiko.PKey):
            pkey = res
        else:
            errors.append(f"RSA: {res}")
            
            # Try Ed25519
            res = try_load(paramiko.Ed25519Key, "Ed25519")
            if isinstance(res, paramiko.PKey):
                pkey = res
            else:
                errors.append(f"Ed25519: {res}")
                
                 # Try ECDSA
                res = try_load(paramiko.ECDSAKey, "ECDSA")
                if isinstance(res, paramiko.PKey):
                    pkey = res
                else:
                    errors.append(f"ECDSA: {res}")

        if not pkey:
            print("\n❌ Failed to load private key:")
            for err in errors:
                print(f"  - {err}")
            print("\nPossible reasons:")
            print("  - Wrong passphrase?")
            print("  - Invalid Key format?")
            print("  - Key type not supported by this script?")
            sys.exit(1)
            
        print("✅ Private Key loaded successfully.")

    except Exception as e:
        print(f"\n❌ Error processing private key: {e}")
        sys.exit(1)

    # 3. Connect
    print("\nAttempting Handshake...")
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    
    try:
        # set timeout to avoid hanging
        client.connect(
            hostname=server_ip,
            username=ssh_user,
            pkey=pkey,
            timeout=10,
            look_for_keys=False, # Disable looking in ~/.ssh/
            allow_agent=False    # Disable SSH agent
        )
        print(f"✅ Connection Established!")
        
        # Test command
        stdin, stdout, stderr = client.exec_command("echo 'SSH Authenticated'")
        print(f"Remote says: {stdout.read().decode().strip()}")
        
        client.close()
        print("\nYou are ready to deploy! 🚀")
        
    except paramiko.AuthenticationException:
        print("❌ Authentication Failed: Server rejected the key.")
        print("  - Verify 'SSH_USER' is correct.")
        print("  - Verify the public key is in ~/.ssh/authorized_keys on the server.")
    except Exception as e:
        print(f"❌ Connection Error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    verify_ssh()
