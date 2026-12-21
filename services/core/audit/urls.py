from django.urls import path

from . import views

app_name = "audit"

urlpatterns = [
    path("", views.audit_list, name="list"),
    path("audits/new/", views.audit_new, name="new"),
    path("audits/<int:number>/", views.audit_detail, name="detail"),
    path("audits/<int:number>/cancel/", views.audit_cancel, name="cancel"),
    path("audits/<int:number>/export/", views.audit_export, name="export"),
    path("audits/<int:number>/answers/<int:answer_id>/", views.answer_detail, name="answer"),
    path("evaluateurs/", views.evaluators, name="evaluators"),
    path("health/live", views.health_live, name="health-live"),
    path("health/ready", views.health_ready, name="health-ready"),
    path("loadtest/cpu", views.loadtest_cpu, name="loadtest-cpu"),
    path("api/v1/meta", views.meta, name="meta"),
]
