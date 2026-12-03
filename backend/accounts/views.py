from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from rest_framework.exceptions import Throttled
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from core.app_client import is_app, issue_token, revoke_token
from core.ratelimit import is_limited

from .models import Agent, Profile
from .serializers import AgentSerializer, ProfileSerializer, RegisterSerializer, UserSerializer

BACKEND = 'django.contrib.auth.backends.ModelBackend'


# ---------------------------------------------------------------- session
def _signed_in(request, user):
    """The website gets a session cookie. The phone app gets a token to keep in its secure storage."""
    if is_app(request):
        return {'user': UserSerializer(user).data, 'token': issue_token(user)}
    login(request, user, backend=BACKEND)
    return {'user': UserSerializer(user).data}


class MeView(APIView):
    """null for guests, so the app can ask without an error."""
    permission_classes = [AllowAny]

    def get(self, request):
        user = request.user
        return Response({'user': UserSerializer(user).data if user.is_authenticated else None})


class RegisterView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        if is_limited(request, 'register', 10):
            raise Throttled(detail='Too many attempts. Please wait a minute.')
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(_signed_in(request, user), status=201)


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        if is_limited(request, 'login', 10):
            raise Throttled(detail='Too many attempts. Please wait a minute.')
        username = str(request.data.get('username', '')).strip()
        password = str(request.data.get('password', ''))
        if '@' in username:
            match = User.objects.filter(email__iexact=username).first()
            username = match.username if match else username
        user = authenticate(request, username=username, password=password)
        if user is None:
            return Response({'error': 'Invalid username or password.'}, status=400)
        return Response(_signed_in(request, user))


class LogoutView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        if is_app(request) and request.user.is_authenticated:
            revoke_token(request.user)
        language = request.session.get('language')
        logout(request)
        if language:
            request.session['language'] = language
        return Response({'user': None})


class ProfileView(APIView):
    def patch(self, request):
        profile, _ = Profile.objects.get_or_create(user=request.user)
        serializer = ProfileSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        request.user.profile = profile
        return Response({'user': UserSerializer(request.user).data})


# ---------------------------------------------------------------- agents
class AgentListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        available = Agent.objects.filter(is_verified=True, is_active=True)
        agents = available
        city, state, language = (request.GET.get(k, '').strip() for k in ('city', 'state', 'language'))
        if city:
            agents = agents.filter(location__icontains=city)
        if state:
            agents = agents.filter(state__iexact=state)
        if language:
            agents = agents.filter(languages__icontains=language)
        order = '-experience_years' if request.GET.get('sort') == 'experience' else '-rating'
        return Response({
            'agents': AgentSerializer(agents.order_by(order, 'name')[:60], many=True).data,
            'states': list(available.order_by('state').values_list('state', flat=True).distinct()),
        })
