Verify artifacts agent_identity signing (Kimi, 2026-12-23):
- msg.txt: test event 'kimi|test|repo=none'
- sig.txt: ssh-keygen -Y sign -n aegis, key agent_kimi (AEGIS_HOME=/tmp/ai_test/home)
- allowed_signers: kimi ssh-ed25519 line
- verify_output.txt: Good "aegis" signature for kimi with ED25519 key SHA256:a3epDzENN+j0LIOVEcrJiEW5V00Z32Uc7qWaxsJ/CSE
- tamper test: modified msg -> "Signature verification failed: incorrect signature" (replay rejected)
No private keys included.
