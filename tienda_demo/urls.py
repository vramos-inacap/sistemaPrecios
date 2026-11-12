from django.urls import path

from . import views

urlpatterns = [
    path("<slug:slug>/producto/<str:sku>/", views.producto, name="demo_producto"),
]
