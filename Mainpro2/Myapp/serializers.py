from rest_framework import serializers
from rest_framework.validators import UniqueTogetherValidator, UniqueValidator

from rest_framework import serializers
from .models import Folder, PersonalFile, File, CommonFile, SharedFile



from .utils import resolve_name  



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

        # Serializer-level unique validators
        for v in self.validators:
            if isinstance(v, (UniqueTogetherValidator, UniqueValidator)) and getattr(v, "queryset", None) is not None:
                v.queryset = v.queryset.using(self.alias)

        # Field-level unique validators
        for field in self.fields.values():
            for val in getattr(field, "validators", []):
                if isinstance(val, UniqueValidator) and getattr(val, "queryset", None) is not None:
                    val.queryset = val.queryset.using(self.alias)


class FolderSerializer(AliasModelSerializer):
    class Meta:
        model = Folder
        fields = "__all__"
    
    def create(self, validated_data):
        obj = Folder(**validated_data)
        obj.full_clean()
        obj.save(using=self.alias)
        return obj

class PersonalFileSerializer(AliasModelSerializer):
    class Meta:
        model = PersonalFile
        fields = "__all__"

    def create(self, validated_data):
        obj = PersonalFile(**validated_data)
        obj.full_clean() 
        obj.save(using=self.alias)  # keep this so it saves to the right DB alias
        return obj
    
class FileSerializer(AliasModelSerializer):
    class Meta:
        model = File
        fields = "__all__"

    def create(self, validated_data):
        obj = File(**validated_data)
        obj.full_clean(using=self.alias)
        obj.save(using=self.alias)
        return obj


class CommonFileSerializer(AliasModelSerializer):
    class Meta:
        model = CommonFile
        fields = "__all__"

    def create(self, validated_data):
        obj = CommonFile(**validated_data)
        obj.full_clean(using=self.alias)
        obj.save(using=self.alias)
        return obj

class SharedFileSerializer(AliasModelSerializer):
    class Meta:
        model = SharedFile
        fields = "__all__"

    def create(self, validated_data):
        obj = SharedFile(**validated_data)
        obj.full_clean(using=self.alias)
        obj.save(using=self.alias)
        return obj
