from rest_framework.response import Response
from rest_framework.views import APIView


class WhoAmIView(APIView):
    """Test-only endpoint using the project's default authentication and permissions."""

    def get(self, request):
        return Response({"client": request.auth.name})
