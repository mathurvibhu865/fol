from django.db import models
from django.db import models


class Folder(models.Model):
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name
    
    
class PersonalFile(models.Model):
    name = models.CharField(max_length=255)
    file = models.FileField(upload_to="personal_files/")   # actual file upload
    uploaded_by_me = models.IntegerField(null=False)
    uploaded_for_me = models.IntegerField(null=False)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} (for {self.uploaded_for_name})"


class File(models.Model):
    folder = models.ForeignKey(Folder, on_delete=models.CASCADE, related_name="files", null=True, blank=True)
    upload = models.FileField(upload_to="files/%Y/%m/%d/")
    filename = models.CharField(max_length=512, blank=True)
    is_common = models.BooleanField(default=False)   # visible to all users when True
    created_at = models.DateTimeField(auto_now_add=True)
    uploaded_for_me=models.IntegerField(null=True)
    uploaded_by_me = models.IntegerField(null=False)

    def save(self, *args, **kwargs):
        if not self.filename and self.upload:
            self.filename = self.upload.name
        super().save(*args, **kwargs)

    def __str__(self):
        return self.filename or str(self.upload.name)
    
    
class CommonFile(models.Model):
    name = models.CharField(max_length=255)
    file = models.FileField(upload_to="common_files/")  # stored in /media/common_files/
    uploaded_by_me = models.IntegerField(null=False)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} (common file)"

class SharedFile(models.Model):
    file = models.ForeignKey(File, on_delete=models.CASCADE, related_name="shared_with")
    shared_with_user_id = models.CharField(max_length=255)  # store recipient's user_id
    shared_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("file", "shared_with_user_id")

    def __str__(self):
        return f"{self.file.filename} → {self.shared_with_user_id}"

