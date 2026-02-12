from rest_framework import serializers
from .models import Activity
from django.utils import timezone

class RecursiveField(serializers.Serializer):
    def to_representation(self, value):
        serializers = self.parent.parent.__class__(value, context=self.context)
        return serializers.data

class ActivitySerializer(serializers.ModelSerializer):
    assigned_to_name = serializers.CharField(source='assigned_to.username', read_only=True)
    created_by_name = serializers.CharField(source='created_by.username', read_only=True)

    children = RecursiveField(many=True, read_only=True)

    class Meta:
        model = Activity
        fields = [
            'id',
            'title',
            'description',
            'activity_type',
            'status',
            'deadline',
            'parent',
            'children',
            'assigned_to',
            'assigned_to_name',
            'created_by_name',
            'created_at',
            'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'children', 'created_by_name', 'assigned_to_name']

    def validate(self, data):
        if 'deadline' in data and data['deadline']:
            if data['deadline'] < timezone.now():
                raise serializers.ValidationError("The deadline cannot be in the past.")
        return data


