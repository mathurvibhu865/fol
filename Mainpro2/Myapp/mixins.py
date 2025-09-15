class RouterTenantContextMixin:
    """
    Example mixin to handle tenant-based DB alias routing.
    """
    def _alias(self):
        # 🔹 Adjust according to your project logic
        return getattr(self.request, "tenant_db_alias", "default")


class TenantSerializerContextMixin:
    """
    Add tenant alias to serializer context.
    """
    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["alias"] = getattr(self, "_alias", lambda: "default")()
        return context


class _TenantDBMixin:
    """
    Common DB mixin for queryset & save operations.
    """
    def get_queryset(self):
        qs = super().get_queryset()
        return qs.using(self._alias())
