from django.http import HttpResponse


def index(request):
    return HttpResponse("NotifyX notifications app is working.")
