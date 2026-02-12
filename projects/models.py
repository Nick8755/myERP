import uuid
from decimal import Decimal

from django.db import models
from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.utils.translation import gettext_lazy as _
from django.utils import timezone
from validators import ValidationError

from core.models import BaseModel

class Activity(BaseModel):
    '''
    Universal model for any activity.
    Fractal structure via "parent" field (Project->Step->Task->SubTask).
    '''

    class Type(models.TextChoices):
        PROJECT = 'project', _('Project')
        MILESTONE = 'MILESTONE', _('Milestone') # Checkpoint in a project
        SPRINT = 'SPRINT', _('Sprint')
        TASK = 'TASK', _('Task')
        SUBTASK = 'SUBTASK', _('Subtask')

    class Status(models.TextChoices):
        BACKLOG = 'BACKLOG', _('Backlog') # Basket of ideas
        TODO = 'TODO', _('To Do')
        IN_PROGRESS = 'IN_PROGRESS', _('In Progress')
        WAITING = 'WAITING', _('Waiting')
        REVIEW = 'REVIEW', _('Review')
        DONE = 'DONE', _('Done')
        CANCELLED = 'CANCELLED', _('Cancelled')

    class Priority(models.IntegerChoices):
        LOW = 1, _('Low')
        MEDIUM = 2, _('Medium')
        HIGH = 3, _('High')
        CRITICAL = 4, _('Critical (Blocker)')

    # Main information
    title = models.CharField(max_length=255, verbose_name=_('Title'))
    description = models.TextField(blank=True, default='', verbose_name=_('Description'))

    # Tags for AGI and search
    tags = ArrayField(
        models.CharField(max_length=50),
        blank=True, default=list,
        verbose_name=_('Tags')
    )

    # Hierarchy
    parent = models.ForeignKey(
        'self',
        on_delete=models.CASCADE,
        null=True, blank=True,
        related_name='children',
        verbose_name=_('Parent Activity')
    )

    # Optimization: direct link to the root project (filled in automatically when saving)
    root_project = models.ForeignKey(
        'self',
        on_delete=models.CASCADE,
        null=True, blank=True,
        related_name='descendant_activities',
        verbose_name=_('Root Project'),
        help_text= _('Reference to the top-level project for optimization')
    )

    # Classification
    activity_type = models.CharField(
        max_length=20,
        choices=Type.choices,
        default=Type.TASK,
        verbose_name=_('Activity Type')
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.TODO,
        verbose_name=_('Status')
    )

    priority = models.IntegerField(
        choices=Priority.choices,
        default=Priority.MEDIUM,
        verbose_name=_('Priority')
    )

    # Team
    team = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name='activities_team',
        blank=True,
        verbose_name=_('Team'),
    )

    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='assigned_activities',
        verbose_name=_('Assignee')
    )

    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_activities',
        verbose_name=_('Author')
    )

    # Planning (deadlines and complexity)
    start_date = models.DateTimeField(null=True, blank=True, verbose_name=_('Start Date'))
    deadline = models.DateTimeField(null=True, blank=True, verbose_name=_('Deadline'))
    finished_at = models.DateTimeField(null=True, blank=True, verbose_name=_('Finished At'))

    estimated_time = models.DecimalField(
        max_digits=10, decimal_places=2,
        blank=True, null=True,
        verbose_name=_('Estimated Time (hours)')
    )

    # Budgets
    budget_planned = models.DecimalField(
        max_digits=14, decimal_places=2,
        default=Decimal('0.00'),
        verbose_name=_('Planned Budget')
    )
    budget_spent = models.DecimalField(
        max_digits=14, decimal_places=2,
        default=Decimal('0.00'),
        verbose_name=_('Spent Budget')
    )

    # AGI Context
    # JSON field for storing any unstructured data found by AI
    metadata = models.JSONField(
        default=dict, blank=True,
        verbose_name=_('AI Metadata'),
        help_text=_('Unstructured data for AGI analysis')
    )

    class Meta:
        verbose_name = _('Activity')
        verbose_name_plural = _('Activities')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['root_project', 'activity_type']),
            models.Index(fields=['status', 'assignee', 'priority']),
            models.Index(fields=['deadline']),
        ]

    def __str__(self):
        return f"[{self.get_activity_type_display()}] {self.title}"

    def clean(self):
        # Validation logic before saving
        # Example: Tasks cannot have Projects as children (hierarchy check)
        if self.parent and self.parent == self:
            raise ValidationError(_('An activity cannot be its own parent.'))

    def save(self, *args, **kwargs):
        # Determine root_project recursively
        if self.parent:
            self.root_project = self.parent.root_project or self.parent
        else:
            self.root_project = None

        super().save(*args, **kwargs)

    @property
    def is_overdue(self):
        if self.deadline and self.status != self.Status.DONE:
            return timezone.now() > self.deadline
        return False


