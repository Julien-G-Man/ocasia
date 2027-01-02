from django.contrib import admin, messages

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
        self._remove_file(request, obj)
        super().delete_model(request, obj)
        MaterialService.forget_cached_lists()

    def delete_queryset(self, request, queryset):
        for obj in queryset:
            self._remove_file(request, obj)
        super().delete_queryset(request, queryset)
        MaterialService.forget_cached_lists()

    def _remove_file(self, request, obj):
        if not MaterialService.remove_file(obj):
            self.message_user(
                request,
                f'The file of "{obj.title}" is still in storage; clean_orphaned_material_files can remove it.',
                messages.WARNING,
            )