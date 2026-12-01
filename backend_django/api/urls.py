from django.urls import path
from . import views

urlpatterns = [
    path('auth/signup', views.signup_view, name='signup'),
    path('auth/signup/', views.signup_view, name='signup_slash'),
    path('auth/login', views.login_view, name='login'),
    path('auth/login/', views.login_view, name='login_slash'),
    path('auth/social', views.social_auth_view, name='social_auth'),
    path('auth/social/', views.social_auth_view, name='social_auth_slash'),
    path('auth/verify-otp', views.verify_otp_view, name='verify_otp'),
    path('auth/verify-otp/', views.verify_otp_view, name='verify_otp_slash'),
    path('auth/resend-otp', views.resend_otp_view, name='resend_otp'),
    path('auth/resend-otp/', views.resend_otp_view, name='resend_otp_slash'),
    path('data', views.data_sync_view, name='data_sync'),
    path('data/', views.data_sync_view, name='data_sync_slash'),

    # Delta Exchange India Automated Broker Integration Endpoints
    path('broker/delta/connect', views.delta_connect_view, name='delta_connect'),
    path('broker/delta/connect/', views.delta_connect_view, name='delta_connect_slash'),
    path('broker/delta/status', views.delta_status_view, name='delta_status'),
    path('broker/delta/status/', views.delta_status_view, name='delta_status_slash'),
    path('broker/delta/sync', views.delta_sync_view, name='delta_sync'),
    path('broker/delta/sync/', views.delta_sync_view, name='delta_sync_slash'),
    path('broker/delta/disconnect', views.delta_disconnect_view, name='delta_disconnect'),
    path('broker/delta/disconnect/', views.delta_disconnect_view, name='delta_disconnect_slash'),
    path('broker/delta/trades', views.delta_trades_view, name='delta_trades'),
    path('broker/delta/trades/', views.delta_trades_view, name='delta_trades_slash'),
    path('broker/delta/trades/<uuid:trade_id>', views.delta_trade_update_view, name='delta_trade_update'),
    path('broker/delta/trades/<uuid:trade_id>/', views.delta_trade_update_view, name='delta_trade_update_slash'),
    path('broker/delta/mock-seed', views.delta_mock_seed_view, name='delta_mock_seed'),
    path('broker/delta/mock-seed/', views.delta_mock_seed_view, name='delta_mock_seed_slash'),
]
