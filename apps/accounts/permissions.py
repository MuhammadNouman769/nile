from functools import wraps
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

FINANCE_GROUP = "Finance"


def is_finance(user):
    return user.is_superuser or user.groups.filter(name=FINANCE_GROUP).exists()


def _guard(test):
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not (request.user.is_staff and test(request.user)):
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return wrapper
    return decorator


staff_required = _guard(lambda u: True)
finance_required = _guard(is_finance)
