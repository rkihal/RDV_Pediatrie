from functools import wraps
from flask import abort, flash, redirect, url_for
from flask_login import current_user


def has_permission(resource, action):
    """Check if the current user has a specific permission."""
    if not current_user.is_authenticated:
        return False
    from models import Permission
    perm = Permission.query.filter_by(
        role_id=current_user.role_id,
        resource=resource,
        action=action
    ).first()
    return perm is not None


def require_permission(resource, action):
    """Decorator that requires a specific permission."""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for('auth.login'))
            if not has_permission(resource, action):
                abort(403)
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def require_role(*roles):
    """Decorator that requires one of the given roles."""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for('auth.login'))
            if current_user.role.name not in roles:
                abort(403)
            return f(*args, **kwargs)
        return decorated_function
    return decorator
