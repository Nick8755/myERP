import contextvars
from django.utils.deprecation import MiddlewareMixin

# Context variable to hold the current user
_current_user = contextvars.ContextVar('current_user', default=None)

def get_current_user():
    return _current_user.get()


class CurrentUserMiddleware:
    def __init__(self, get_response): # One-time configuration and initialization
        self.get_response = get_response

    def __call__(self, request):
        # Code to be executed for each request before
        # the view (and later middleware) are called.
        token = None
        user = getattr(request, 'user', None)

    # check if user is authenticated
        if user and user.is_authenticated:
            token = _current_user.set(user)

        try:
            response = self.get_response(request)
        finally:
            if token:
                _current_user.reset(token)
        return response


