from django.contrib import admin, messages
from django.utils.html import format_html, mark_safe
from django.utils.translation import gettext_lazy as _
from .models import Activity

# Custom Filters.
# Filter for separating root projects and subprojects.
class HierarchyFilter (admin.SimpleListFilter):
    title = _('Hierarchy level')
    parameter_name = 'hierarchy_level'

    def lookups(self, request, model_admin):
        return (
        ('root', _('Root projects')),
        ('children', _('Subprojects')),
        )

    def queryset(self, request, queryset):
        if self.value() == 'root':
            return queryset.filter(parent__isnull=True)
        if self.value() == 'children':
            return queryset.filter(parent__isnull=False)
        return queryset

@admin.register(Activity)
class ActivityAdmin(admin.ModelAdmin):
    """
    Extended admin for Activity.
    Includes tree visualization and bulk actions.
    """
    save_on_top =True # Save buttons at both the top and bottom (convenient for long forms)
    list_per_page = 50 # More items per page for ERP

    fieldsets = (
        (_('General information'), {
         'fields': ('title', 'description', 'activity_type')
        }),
        (_('Hierarchy and Responsible'), {
         'fields': ('parent', 'assignee', 'author')
        }),
        (_('Status and deadlines'), {
            'fields': ('status', 'priority', 'deadline', 'finished_at')
        }),
        (_('System information'), {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

    list_display = (
        'get_tree_name',
        'activity_type',
        'status_colored',
        'priority',
        'assignee_link',
        'deadline',
    )

    list_display_links = ('get_tree_name',) # Clicking on the title opens the editing window

    list_filter = (
        HierarchyFilter,
        'activity_type',
        'status',
        'priority',
        ('deadline', admin.DateFieldListFilter),

    )

    search_fields = ('title', 'description')
    autocomplete_fields = ['parent', 'assignee']
    readonly_fields = ('created_at', 'updated_at')
    filter_horizontal = ('team',) # Field 'team' does not exist in the model

    actions = ['make_in_progress', 'make_done', 'make_cancelled']

    # Optimization of requests
    def get_queryset(self, request):
        return super().get_queryset(request).select_related('parent__parent', 'assignee')

    # Visuals
    @admin.display(description=_('Structure'), ordering='title')
    def get_tree_name(self, obj):
        """
        Example:
        Project A
            Step 1
                Task 1
        """
        prefix = ""
        if obj.parent:
            prefix = '- '
            # For the MVP, we check only one level (for speed).
            if obj.parent.parent_id:
                prefix = '——'

        # Bold for root projects
        name_html = obj.title
        if not obj.parent:
            name_html = f'<b>{obj.title}</b>'
        return format_html(f"<span style='color: #666;'>{prefix}</span>{name_html}")

    @admin.display(description=_('Status'), ordering='status')
    def status_colored(self, obj):
        colors = {
            'DRAFT': '#bdc3c7',  # GRAY
            'TODO': '#3498db',   # BLUE
            'IN_PROGRESS': '#f39c12', # ORANGE
            'REVIEW': '#9b59b6', # PURPLE
            'DONE': '#27ae60',   # GREEN
            'CANCELED': '#c0392b',   # RED
        }
        color = colors.get (obj.status, '#333')
        return format_html(
            '<span style="color: white; background-color: {}; padding: 3px 6px; border-radius: 4px; font-weight: bold; font-size: 11px;">{}</span>',
            color,
            obj.get_status_display()
        )

    @admin.display(description=_('Assignee'), ordering='assignee')
    def assignee_link(self, obj):
        return obj.assignee

    # Bulk Actions
    @admin.action(description=_('Change to "IN_PROGRESS"'))
    def make_in_progress(self, request, queryset):
        updated = queryset.update(status='IN_PROGRESS')
        self.message_user(request, _(f'Updated records: {updated}'), level=messages.INFO)

    @admin.action(description=_('Change to "DONE"'))
    def make_done(self, request, queryset):
        # Check: we cannot close a task/project if it has unfinished subtasks (children).
        active_statuses = ['DRAFT', 'TODO', 'IN_PROGRESS', 'REVIEW']
        # Find among the selected tasks those that HAVE children in active status.
        # distinct() is needed so that a parent is not included in the sample twice if it has two active subtasks.
        blocked_ids = queryset.filter(children__status__in=active_statuses).values_list('id', flat=True)

        valid_queryset = queryset.exclude(id__in=blocked_ids)
        blocked_count = len(blocked_ids)

        updated_count = valid_queryset.update(status='DONE')

        if updated_count > 0:
            self.message_user(
                request,
                _(f'Tasks successfully DONE: {updated_count}.'),
                level=messages.SUCCESS
            )
        if blocked_count > 0:
            self.message_user(
                request,
                _(f'No updated: {blocked_count}. Contains uncompleted tasks.'),
                level=messages.WARNING
            )

    @admin.action(description=_('Change to "CANCELED"'))
    def make_cancelled(self, request, queryset):
        updated = queryset.update(status='CANCELED')
        self.message_user(request, _(f'Canceled tasks: {updated}'), level=messages.INFO)
