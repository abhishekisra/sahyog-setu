from django.urls import path
from . import trainer_quizzes, views
from . import group_show
from . import weak_topics
from . import activity
from . import trainer_accounts
from . import insights
from . import sessions
from . import share_image
from . import champion
from . import daily

urlpatterns = [
    path('quizzes/', views.QuizListView.as_view(), name='quiz_list'),
    path('quiz/<int:quiz_id>/take/', views.QuizTakeView.as_view(), name='quiz_take'),
    # 2026-12-01 Group Quiz Show (groups answer together; certificates in each group's name)
    path('quiz/group/', group_show.show_home, name='group_show_home'),
    path('quiz/group/analysis/', group_show.show_analysis, name='group_show_analysis'),
    path('quiz/group/public-summary/', group_show.public_summary, name='group_show_public_summary'),
    path('quiz/group/reach-districts/', group_show.reach_districts, name='quiz_group_reach_districts'),
    path('quiz/group/fo-feed/', group_show.fo_feed, name='group_show_fo_feed'),
    path('quiz/group/<int:pk>/', group_show.show_host, name='group_show_host'),
    path('quiz/group/<int:pk>/state/', group_show.show_state, name='group_show_state'),
    path('quiz/group/<int:pk>/act/', group_show.show_act, name='group_show_act'),
    path('quiz/group/<int:pk>/result/', group_show.show_result, name='group_show_result'),
    path('quiz/group/<int:pk>/certificate/<int:g>.<str:fmt>', group_show.show_certificate, name='group_show_certificate'),
    path('quiz/<int:quiz_id>/answer/', views.quiz_answer, name='quiz_answer'),
    path('quiz/<int:quiz_id>/fifty/', views.quiz_fifty, name='quiz_fifty'),
    # Keyed by the ATTEMPT's pk, not quiz_id -- that's what makes a resubmit
    # (double-tap, network retry, replayed offline-queue POST) idempotent:
    # the same URL always finds the same row regardless of its completed_at
    # state, so quiz_submit's "already done" short-circuit actually works.
    path('quiz/submit/<int:pk>/', views.quiz_submit, name='quiz_submit'),
    path('quiz/result/<int:pk>/', views.QuizResultView.as_view(), name='quiz_result'),
    path('quiz/<int:quiz_id>/leaderboard/', views.QuizLeaderboardView.as_view(), name='quiz_leaderboard'),
    path('quiz/certificate/<int:pk>/', views.CertificateView.as_view(), name='quiz_certificate'),
    path('quiz/<int:quiz_id>/signature/<int:n>/', views.quiz_signature, name='quiz_signature'),
    path('quiz/certificate/<int:pk>/download/', views.CertificateImageDownloadView.as_view(), name='quiz_certificate_download'),
    path('quiz/certificate/<int:pk>/pdf/', views.CertificatePdfDownloadView.as_view(), name='quiz_certificate_pdf'),
    path('quiz/certificate/<int:pk>/story/', views.CertificateStoryDownloadView.as_view(), name='quiz_certificate_story'),
    # <path:...>, not <str:...> -- certificate IDs are now "SAHYOG/MM/YY/NN"
    # and contain literal "/" characters, which <str:> can't match at all
    # (it explicitly excludes "/"). <path:> matches any character including
    # "/", and {% url %}/reverse() interpolate it back out the same way.
    path('certificate/verify/', views.verify_certificate_lookup, name='verify_certificate_lookup'),
    path('certificate/verify/<path:cert_id>/', views.verify_certificate, name='verify_certificate'),
    path('quiz-analytics/', views.QuizAnalyticsView.as_view(), name='quiz_analytics'),
    path('trainer/login/', views.TrainerLoginView.as_view(), name='trainer_login'),
    path('trainer/logout/', views.trainer_logout, name='trainer_logout'),
    path('trainer/', views.trainer_dashboard, name='trainer_dashboard'),
    path('trainer/training/<int:pk>/weak-topics/', weak_topics.training_weak_topics, name='trainer_weak_topics'),
    # 2026-12-04 quiz sessions: trainer QR/code -> participants join without login -> live screen + instant report
    path('trainer/session/new/', sessions.session_new, name='quiz_session_new'),
    path('trainer/profile/', sessions.trainer_profile, name='trainer_profile'),
    path('trainer/signature/', sessions.trainer_signature, name='trainer_signature'),
    path('trainer/signature/image.png', sessions.trainer_signature_image, name='trainer_signature_image'),
    path('trainer/signature/decide/', sessions.trainer_signature_decide, name='trainer_signature_decide'),
    path('trainer/kit/', sessions.trainer_kit, name='trainer_kit'),
    path('trainer/quizzes/', trainer_quizzes.my_quizzes, name='trainer_quizzes'),
    path('trainer/quizzes/new/', trainer_quizzes.new_quiz, name='trainer_quiz_new'),
    path('trainer/quizzes/template.csv', trainer_quizzes.sample_csv, name='trainer_quiz_sample'),
    path('trainer/quizzes/<int:pk>/delete/', trainer_quizzes.delete_quiz, name='trainer_quiz_delete'),
    path('trainer/quizzes/decide/', trainer_quizzes.quiz_decide, name='trainer_quiz_decide'),
    path('trainer/session/<int:pk>/poster/', sessions.session_poster, name='quiz_session_poster'),
    path('trainer/session/<int:pk>/', sessions.session_live, name='quiz_session_live'),
    path('trainer/session/<int:pk>/live/', sessions.session_live_json, name='quiz_session_live_json'),
    path('trainer/session/<int:pk>/qr.png', sessions.session_qr, name='quiz_session_qr'),
    path('trainer/session/<int:pk>/close/', sessions.session_close, name='quiz_session_close'),
    path('trainer/session/<int:pk>/report/', sessions.session_report_page, name='quiz_session_report'),
    path('quiz/session-report/<int:pk>/<str:token>/', sessions.session_report_public, name='quiz_session_report_public'),
    path('quiz/session/fo-feed/', sessions.session_fo_feed, name='quiz_session_fo_feed'),
    path('quiz/join/', sessions.session_enter, name='quiz_session_enter'),
    path('quiz/join/<str:code>/', sessions.session_join, name='quiz_session_join'),
    path('trainer/signup/', trainer_accounts.trainer_signup, name='trainer_signup'),
    path('trainer/approval/', trainer_accounts.trainer_application_decide, name='trainer_application_decide'),
    path('trainer/training/add/', trainer_accounts.trainer_add_training, name='trainer_add_training'),
    path('quiz-analytics/insights/', insights.insights_page, name='quiz_insights'),
    path('quiz-analytics/mis-feed/', insights.mis_feed, name='quiz_insights_mis_feed'),
    path('quiz-analytics/activity-feed/', activity.activity_feed, name='quiz_activity_feed'),
    path('quiz-analytics/export/', views.quiz_analytics_export, name='quiz_analytics_export'),
    path('quiz-analytics/participants/', views.ParticipantsListView.as_view(), name='quiz_participants'),
    path('quiz-analytics/participants/<int:user_id>/', views.ParticipantDetailView.as_view(), name='quiz_participant_detail'),
    path('quiz-analytics/attempt/<int:pk>/', views.AdminAttemptDetailView.as_view(), name='quiz_admin_attempt_detail'),
    path('my-results/', views.MyResultsView.as_view(), name='my_results'),
    # slug routes last -- quiz/<slug>/ is a single path segment, so it can't
    # structurally collide with the multi-segment routes above (quiz/<id>/take/,
    # quiz/certificate/<pk>/, etc), but keeping it last is the clearest order.
    path('quiz/<slug:slug>/go/', sessions.quiz_go, name='quiz_go'),
    path('quiz/<slug:slug>/go/qr.png', sessions.quiz_go_qr, name='quiz_go_qr'),
    path('quiz/<slug:slug>/poster/', sessions.quiz_go_poster, name='quiz_go_poster'),
    path('quiz/<slug:slug>/qr/', views.quiz_qr_code, name='quiz_qr'),
    path('quiz/<slug:slug>/share.png', share_image.quiz_share_image, name='quiz_share_image'),
    # 2026-12-09 Jaagruk Champion ladder game
    path('quiz/<slug:slug>/champion/', champion.champion_page, name='champion_page'),
    path('quiz/daily/', daily.daily_page, name='daily_question'),
    path('quiz/daily/answer/', daily.daily_answer, name='daily_answer'),
    path('quiz/<int:quiz_id>/champion/act/', champion.champion_act, name='champion_act'),
    path('quiz/champion-card/<str:token>.png', champion.champion_card, name='champion_card'),
    path('quiz/sitemap.xml', share_image.sitemap_quizzes, name='sitemap_quizzes'),
    path('quiz/<slug:slug>/', views.QuizLandingView.as_view(), name='quiz_landing'),
]
