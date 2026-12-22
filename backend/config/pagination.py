from rest_framework.pagination import PageNumberPagination


class DefaultPagination(PageNumberPagination):
    """50 éléments par page ; `?page_size=` jusqu'à 200 (par exemple pour la feuille de notes d'une classe)."""

    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 200
