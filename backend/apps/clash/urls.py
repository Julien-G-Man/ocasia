from django.urls import path
from . import views

urlpatterns = [
    path("clash/create/",                    views.CreateClashView.as_view(),       name="clash_create"),
    path("clash/join/",                      views.JoinClashView.as_view(),         name="clash_join"),
    path("clash/my/",                        views.MyClashesView.as_view(),         name="clash_my"),
    path("clash/my/<str:room_code>/",        views.MyClashDetailView.as_view(),     name="clash_my_detail"),
    path("clash/admin/",                     views.AdminClashListView.as_view(),    name="clash_admin_list"),
    path("clash/admin/<str:room_code>/",     views.AdminClashDetailView.as_view(),  name="clash_admin_detail"),
    path("clash/<str:room_code>/",           views.RoomInfoView.as_view(),          name="clash_room_info"),
    path("clash/<str:room_code>/results/",   views.ClashResultsView.as_view(),      name="clash_results"),
]
