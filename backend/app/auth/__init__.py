"""Accounts: email/password authentication with server-side sessions (checkpoint C5).

  emails.py     normalisation and validation of email addresses
  passwords.py  Argon2id hashing (argon2-cffi), password rules, constant-work verification
  sessions.py   opaque session tokens (hashed at rest), derived CSRF tokens, cookie handling
  deps.py       FastAPI dependencies: current user, CSRF check
"""
