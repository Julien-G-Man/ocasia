from django.contrib import admin, messages
from django.http import HttpResponseRedirect
from django.urls import reverse

from .models import Material
from .services import MaterialService


@admin.register(Material)
class MaterialAdmin(admin.ModelAdmin):
    list_display  = ('title', 'subject', 'uploaded_by', 'file_size_display', 'download_count', 'is_active', 'created_at')
    list_filter   = ('is_active', 'subject', 'created_at')
    search_fields = ('title', 'description', 'uploaded_by__username', 'uploaded_by__email')
    readonly_fields = ('download_count', 'file_size', 'file_type', 'original_filename', 'created_at', 'updated_at')
    ordering      = ('-created_at',)

    actions = ['soft_delete', 'restore']

    @admin.action(description='Soft-delete selected materials')
    def soft_delete(self, request, queryset):
        queryset.update(is_active=False)
        MaterialService.forget_cached_lists()

    @admin.action(description='Restore selected materials')
    def restore(self, request, queryset):
        queryset.update(is_active=True)
        MaterialService.forget_cached_lists()

    def delete_model(self, request, obj):
        if not self._remove_file(request, obj, deleting=[obj.id]):
            request.file_kept = True
            return
        super().delete_model(request, obj)
        MaterialService.forget_cached_lists()

    def delete_queryset(self, request, queryset):
        ids = [obj.id for obj in queryset]
        removed = [obj.id for obj in queryset if self._remove_file(request, obj, deleting=ids)]
        super().delete_queryset(request, queryset.filter(id__in=removed))
        MaterialService.forget_cached_lists()

    def response_delete(self, request, obj_display, obj_id):
        # Skips Django's "deleted successfully" message when the material was kept.
        if getattr(request, 'file_kept', False):
            return HttpResponseRedirect(reverse('admin:materials_material_changelist'))
        return super().response_delete(request, obj_display, obj_id)

    def _remove_file(self, request, obj, deleting) -> bool:
        removed = MaterialService.remove_file(obj, deleting)
        if not removed:
            self.message_user(
                request,
                f'"{obj.title}" was not deleted because its file could not be removed. Please try again.',
                messages.ERROR,
            )
        return removed
