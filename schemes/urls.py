from django.urls import path, re_path
from . import views
from . import my_schemes_views
from . import sitemap_views
from . import topics

urlpatterns = [
    path('central-schemes-viewer/', views.central_category_finder, name='central_category_finder'),
    path('state-schemes-viewer/', views.state_category_finder, name='state_category_finder'),
    path('state-schemes-viewer/photo-credits/', views.state_photo_credits, name='state_photo_credits'),
    path('scheme-viewer/', views.scheme_finder, name='scheme_finder'),
    path('scheme-viewer/search/', views.scheme_search_light, name='scheme_search_light'),
    path('entrepreneurship/business-related-schemes-viewer/', views.business_related_scheme_finder, name='business_related_scheme_finder'),
    path('entrepreneurship/business-related-schemes-viewer/search/', views.business_related_scheme_search_light, name='business_related_scheme_search_light'),
    # "Mere liye yojanayein" (2026-11-06)
    path('my-schemes/', my_schemes_views.my_schemes, name='my_schemes'),
    path('my-schemes/profile/', my_schemes_views.my_schemes_profile, name='my_schemes_profile'),
    path('my-schemes/save/<int:scheme_id>/', my_schemes_views.toggle_saved, name='my_schemes_toggle_saved'),
    path('my-schemes/saved-ids/', my_schemes_views.saved_ids, name='my_schemes_saved_ids'),
    path('my-schemes/eligible-count/', my_schemes_views.eligible_count, name='my_schemes_eligible_count'),
    # 2026-12-12: a topic slug always starts with a letter, so /pages-viewer/<number>/ (About Us, Terms, ...) reaches pages.page_detail
    re_path(r'^pages-viewer/(?P<slug>[a-z][-a-z0-9_]*)/$', topics.topic_page, name='topic_page'),   # 2026-12-11 SEO topic pages
    path('sitemap-schemes.xml', sitemap_views.sitemap_schemes, name='sitemap_schemes'),   # 2026-11-08 Google visibility
]
