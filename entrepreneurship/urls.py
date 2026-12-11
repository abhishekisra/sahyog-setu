from django.urls import path
from . import views
from . import udyam_views, bplan

urlpatterns = [
    path('entrepreneurship-viewer/', views.entrepreneurship_finder, name='entrepreneurship_finder'),
    # 2026-12-11 Entrepreneurship A to Z (udyam_views.py)
    path('entrepreneurship-viewer/start/', udyam_views.hub, name='udyam_hub'),
    path('entrepreneurship-viewer/business-guides/', udyam_views.guides, name='udyam_guides'),
    path('entrepreneurship-viewer/business-guides/<slug:slug>/', udyam_views.guide, name='udyam_guide'),
    path('entrepreneurship-viewer/project-report/', udyam_views.report, name='udyam_report_blank'),
    path('entrepreneurship-viewer/project-report/<slug:slug>/', udyam_views.report, name='udyam_report'),
    path('entrepreneurship-viewer/check-eligibility/', udyam_views.eligibility, name='udyam_eligibility'),
    path('entrepreneurship-viewer/shg-legal-guide/', udyam_views.shg, name='udyam_shg'),
    path('entrepreneurship-viewer/selling-guide/', udyam_views.selling, name='udyam_selling'),
    path('entrepreneurship-viewer/calculators/', udyam_views.calculators, name='udyam_calculators'),
    path('entrepreneurship-viewer/udyami-ready/', udyam_views.udyami_ready, name='udyami_ready'),
    path('entrepreneurship-viewer/entity-registration/', udyam_views.step_page, {'key': 'entity'}, name='udyam_entity'),
    path('entrepreneurship-viewer/legal-compliance/', udyam_views.step_page, {'key': 'legal'}, name='udyam_legal'),
    path('entrepreneurship-viewer/branding-packaging-bookkeeping/', udyam_views.step_page, {'key': 'brand'}, name='udyam_brand'),
    path('entrepreneurship-viewer/business-plan-guide/', bplan.business_plan_guide, name='business_plan_guide'),
    path('entrepreneurship-viewer/business-plan/', bplan.business_plan, name='business_plan_form'),
    path('entrepreneurship-viewer/business-plan/<slug:slug>/', bplan.business_plan, name='business_plan_form_b'),
    path('entrepreneurship-viewer/udyami-ready/certificate.<str:fmt>', udyam_views.udyami_ready_file, name='udyami_ready_file'),
]
