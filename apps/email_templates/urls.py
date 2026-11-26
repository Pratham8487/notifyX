from rest_framework.routers import SimpleRouter

from apps.email_templates.views import EmailTemplateViewSet

app_name = "email_templates"

router = SimpleRouter()
router.register("templates", EmailTemplateViewSet, basename="template")

urlpatterns = router.urls
