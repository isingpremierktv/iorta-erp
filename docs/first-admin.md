# Creating the first administrator

Run this once, from the `backend` folder with the virtual environment active.
It asks for a password and stores only its hash.

```
python -c "import getpass; from app.db import SessionLocal; from app.models import User, Role, UserRole; from app.security import hash_secret; db=SessionLocal(); u=User(username='admin', display_name='Administrator', password_hash=hash_secret(getpass.getpass('New admin password: '))); db.add(u); db.flush(); db.add(UserRole(user_id=u.id, role_id=db.query(Role).filter_by(code='admin').one().id)); db.commit(); print('Admin created')"
```

Change the password at first login. Give everyone else their own account; never share the admin login.
