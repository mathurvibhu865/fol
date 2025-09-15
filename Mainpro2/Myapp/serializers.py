from rest_framework import serializers
from rest_framework.validators import UniqueValidator, UniqueTogetherValidator

from .models import FileMime, FileConfig, Folder, File, FileShare, AuditLog


# ---------- Base alias-aware serializer ----------

class AliasContextMixin:
    @property
    def alias(self) -> str:
        alias = self.context.get("alias")
        if not alias:
            raise RuntimeError("Serializer context missing 'alias'.")
        return alias


class AliasModelSerializer(AliasContextMixin, serializers.ModelSerializer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Make all unique validators hit the right DB alias
        for v in self.validators:
            if isinstance(v, (UniqueTogetherValidator, UniqueValidator)) and getattr(v, "queryset", None):
                v.queryset = v.queryset.using(self.alias)

        # Field-level unique validators
        for field in self.fields.values():
            for val in getattr(field, "validators", []):
                if isinstance(val, UniqueValidator) and getattr(val, "queryset", None):
                    val.queryset = val.queryset.using(self.alias)

    # Ensure create/save uses the alias DB
    def create(self, validated_data):
        model_cls = self.Meta.model
        obj = model_cls(**validated_data)
        obj.save(using=self.alias)
        return obj

    # Ensure updates save to the alias DB
    def update(self, instance, validated_data):
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save(using=self.alias)
        return instance


# ---------- FileConfig ----------

class FileConfigSerializer(AliasModelSerializer):
    class Meta:
        model = FileConfig
        fields = "__all__"


# ---------- Folder ----------

class FolderSerializer(AliasModelSerializer):
    class Meta:
        model = Folder
        fields = "__all__"


# ---------- File ----------

# class FileSerializer(AliasModelSerializer):
#     # point FK queryset to tenant alias
#     folder = serializers.PrimaryKeyRelatedField(
#         queryset=Folder.objects.none(), allow_null=True, required=False
#     )

#     class Meta:
#         model = File
#         fields = "__all__"
#         read_only_fields = ["uploaded_at"]

#     def __init__(self, *args, **kwargs):
#         super().__init__(*args, **kwargs)
#         self.fields["folder"].queryset = Folder.objects.using(self.alias).all()

#     def create(self, validated_data):
#         # Auto-fill uploader if not provided
#         if "uploaded_by_id" not in validated_data or validated_data.get("uploaded_by_id") in (None, ""):
#             user = getattr(self.context.get("request"), "user", None)
#             validated_data["uploaded_by_id"] = getattr(user, "id", None)
#         return super().create(validated_data)

class FileSerializer(AliasModelSerializer):
    folder = serializers.PrimaryKeyRelatedField(
        queryset=Folder.objects.none(), allow_null=True, required=False
    )
    file_url = serializers.SerializerMethodField()

    class Meta:
        model = File
        fields = "__all__"
        read_only_fields = ["uploaded_at", "uploaded_by_id"]

    def get_file_url(self, obj):
        request = self.context.get("request")
        if request is None:
            return None
        return request.build_absolute_uri(obj.file.url) if obj.file else None

    def __init__(self, *args, **kwargs):   # 👈 FIXED
        super().__init__(*args, **kwargs)
        # important: queryset needs alias context
        self.fields["folder"].queryset = Folder.objects.using(self.alias).all()

    def create(self, validated_data):
        user = getattr(self.context.get("request"), "user", None)
        validated_data["uploaded_by_id"] = getattr(user, "id", None)
        return super().create(validated_data)


class FileShareSerializer(AliasModelSerializer):
    file = serializers.PrimaryKeyRelatedField(queryset=File.objects.none())

    class Meta:
        model = FileShare
        # fields = "__all__"
        fields = ['name', 'file', 'folder', 'is_common']
        read_only_fields = ["shared_at"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["file"].queryset = File.objects.using(self.alias).all()

    def create(self, validated_data):
        # backfill shared_by_id if missing
        if "shared_by_id" not in validated_data or validated_data.get("shared_by_id") in (None, ""):
            user = getattr(self.context.get("request"), "user", None)
            validated_data["shared_by_id"] = getattr(user, "id", None)
        return super().create(validated_data)


# ---------- AuditLog (read-only via views) ----------

class AuditLogSerializer(AliasModelSerializer):
    class Meta:
        model = AuditLog
        fields = "__all__"
        read_only_fields = ["timestamp"]