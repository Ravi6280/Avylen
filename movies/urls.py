from django.urls import path
from . import seo, views
from .catalogue_discovery import catalogue_discovery
from .catalogue_batch import catalogue_batch

urlpatterns = [
    path("robots.txt", seo.robots, name="robots"),
    path("sitemap.xml", seo.sitemap, name="sitemap"),
    path("genres/<slug:slug>/", views.genre_page, name="genre_page"),
    path("guides/<slug:key>/", views.guide, name="guide"),
    path("", views.home, name="home"),
    path("search/titles/", views.search_titles, name="search_titles"),
    path("search/", views.search_movies, name="search_movies"),
    path("title/<slug:slug>/", views.movie_detail, name="movie_detail"),
    path("watch/<slug:slug>/", views.watch_title, name="watch_title"),
    path("title/<slug:slug>/rate/", views.rate_title, name="rate_title"),
    path("catalogue-discovery/", catalogue_discovery, name="catalogue_discovery"),
    path("catalogue-batch/", catalogue_batch, name="catalogue_batch"),
]


