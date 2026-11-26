"""
URL configuration for rdgen project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
import django

from rdgenerator import views as views
from rdgenerator import api_views as api_views
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.contrib.auth.views import redirect_to_login
from django.conf import settings
from django_otp.admin import OTPAdminSite
from rdgenerator import twofa
from rdgenerator import template_views

# Admin-Oberflaeche: Anmeldung immer ueber /login/ (mit 2FA); bei Pflicht-2FA nur mit bestaetigtem Code
if settings.REQUIRE_2FA_FOR_ADMINS:
    admin.site.__class__ = OTPAdminSite
admin.site.login = lambda request, extra_context=None: redirect_to_login(request.get_full_path())
if django.__version__.split('.')[0]>='4':
    from django.urls import re_path as url
else:
    from django.conf.urls import  url, include

urlpatterns = [
    url(r'^login/$', twofa.login_view, name='login'),
    url(r'^login/2fa/$', twofa.login_2fa_view, name='login_2fa'),
    url(r'^2fa/$', twofa.setup_view, name='twofa_setup'),
    url(r'^logout/$', auth_views.LogoutView.as_view(), name='logout'),
    url(r'^admin/', admin.site.urls),
    url(r'^access_mode$', views.set_access_mode),
    url(r'^templates/list$', template_views.list_templates),
    url(r'^templates/get$', template_views.get_template),
    url(r'^templates/save$', template_views.save_template),
    url(r'^templates/delete$', template_views.delete_template),
    url(r'^$',views.generator_view),
    url(r'^generator',views.generator_view),
    url(r'^check_for_file',views.check_for_file),
    url(r'^download',views.download),
    url(r'^creategh',views.create_github_run),
    url(r'^updategh',views.update_github_run),
    # Deaktiviert: startgh wird nirgends genutzt und startete ohne Pruefung beliebige Workflows
    #url(r'^startgh',views.startgh),
    url(r'^get_png',views.get_png),
    url(r'^save_custom_client',views.save_custom_client),
    url(r'^get_zip',views.get_zip),
    url(r'^cleanzip',views.cleanup_secrets),
    # JSON API endpoints
    url(r'^api/generate$',api_views.api_generate),
    url(r'^api/status$',api_views.api_status),
]
