"""Punto de entrada del contrato versionado."""

from django.urls import include, path

from apps.accounts.views import AccountDetailView, AccountsView
from apps.categories.views import CategoriesView, CategoryDetailView
from apps.dashboard.views import DashboardView
from apps.transactions.views import AccountBalanceView, MovementDetailView, TransactionsView
from apps.users.views import CsrfView, CurrentUserView, LoginView, LogoutView

api_v1 = [
    path("auth/csrf/", CsrfView.as_view(), name="csrf"),
    path("auth/login/", LoginView.as_view(), name="login"),
    path("auth/logout/", LogoutView.as_view(), name="logout"),
    path("users/me/", CurrentUserView.as_view(), name="current_user"),
    path("accounts/", AccountsView.as_view(), name="accounts"),
    path("accounts/<uuid:id>/", AccountDetailView.as_view(), name="account_detail"),
    path("categories/", CategoriesView.as_view(), name="categories"),
    path("categories/<uuid:id>/", CategoryDetailView.as_view(), name="category_detail"),
    path("transactions/", TransactionsView.as_view(), name="transactions"),
    path("transactions/<uuid:id>/", MovementDetailView.as_view(), name="movement_detail"),
    path("accounts/<uuid:id>/balance/", AccountBalanceView.as_view(), name="account_balance"),
    path("dashboard/", DashboardView.as_view(), name="dashboard"),
]
urlpatterns = [path("api/v1/", include((api_v1, "api_v1")))]
