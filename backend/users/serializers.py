from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Value
from django.db.models.functions import Replace, Upper
from rest_framework import serializers

from .models import User
from .student_info import StudentInfoValidationMixin


def _validate_password(password, user=None):
    try:
        password_validation.validate_password(password, user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(list(exc.messages)) from exc
    return password


def _unique_email(value, instance=None):
    email = value.strip().lower()
    queryset = User.objects.filter(email__iexact=email)
    if instance is not None:
        queryset = queryset.exclude(pk=instance.pk)
    if queryset.exists():
        raise serializers.ValidationError('An account with this email already exists.')
    return email


def _unique_student_id(value, instance=None):
    student_id = (value or '').strip()
    if not student_id:
        return None
    # Compared without case or hyphen, so 023a12345 matches 023A-12345.
    compact = student_id.replace('-', '').upper()
    queryset = User.objects.annotate(
        compact_id=Upper(Replace('student_id', Value('-'), Value(''))),
    ).filter(compact_id=compact)
    if instance is not None:
        queryset = queryset.exclude(pk=instance.pk)
    if queryset.exists():
        raise serializers.ValidationError('This student ID is already registered.')
    return student_id


def _require_school_details(attrs, instance=None):
    """Require school details while preserving existing incomplete program data."""
    classification = attrs.get('classification', getattr(instance, 'classification', None))
    if classification == User.Classification.VISITOR:
        return

    student_id = attrs.get('student_id', getattr(instance, 'student_id', None))
    program = attrs.get('program', getattr(instance, 'program', ''))
    existing_without_program = (
        instance is not None and instance.is_student and not instance.program
        and instance.classification != User.Classification.VISITOR
        and classification != User.Classification.IRREGULAR
    )
    errors = {}
    if not student_id:
        errors['student_id'] = 'Enter your student ID.'
    if not program and not existing_without_program:
        errors['program'] = 'Choose a program from the list.'
    if errors:
        raise serializers.ValidationError(errors)


class UserSerializer(serializers.ModelSerializer):
    """The signed-in user's own account, as returned by the auth endpoints."""

    full_name = serializers.CharField(read_only=True)
    can_manage_resources = serializers.BooleanField(
        source='can_manage_library_resources', read_only=True
    )

    class Meta:
        model = User
        fields = [
            'id', 'email', 'first_name', 'last_name', 'full_name', 'role',
            'classification', 'student_id', 'program', 'year_level', 'phone',
            'can_manage_resources', 'date_joined',
        ]
        read_only_fields = fields


class RegisterSerializer(StudentInfoValidationMixin, serializers.ModelSerializer):
    """Public self-registration. Always creates a Student, whatever is sent."""

    # Checked in StudentInfoValidationMixin, so an older value can be kept as it is.
    year_level = serializers.IntegerField(required=False, allow_null=True)

    password = serializers.CharField(write_only=True, trim_whitespace=False)
    confirm_password = serializers.CharField(write_only=True, trim_whitespace=False)
    student_id = serializers.CharField(max_length=20, required=False, allow_blank=True, allow_null=True)

    class Meta:
        model = User
        fields = [
            'email', 'first_name', 'last_name', 'classification', 'student_id', 'program',
            'year_level', 'phone', 'password', 'confirm_password',
        ]

    def validate_email(self, value):
        return _unique_email(value)

    def validate_student_id(self, value):
        return _unique_student_id(self.clean_student_id(value))

    def validate(self, attrs):
        _require_school_details(attrs)
        if attrs['password'] != attrs.pop('confirm_password'):
            raise serializers.ValidationError({'confirm_password': 'Passwords do not match.'})
        candidate = User(
            email=attrs['email'], first_name=attrs['first_name'], last_name=attrs['last_name']
        )
        try:
            _validate_password(attrs['password'], candidate)
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({'password': exc.detail}) from exc
        return attrs

    def create(self, validated_data):
        password = validated_data.pop('password')
        return User.objects.create_user(
            password=password, role=User.Role.STUDENT, **validated_data
        )


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(trim_whitespace=False)


class ProfileUpdateSerializer(StudentInfoValidationMixin, serializers.ModelSerializer):
    """What a user may change about their own account."""

    # Checked in StudentInfoValidationMixin, so an older value can be kept as it is.
    year_level = serializers.IntegerField(required=False, allow_null=True)

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'phone', 'program', 'year_level']

    def validate_program(self, value):
        program = super().validate_program(value)
        user = self.instance
        if user.is_student and user.classification != User.Classification.VISITOR and user.program and not program:
            raise serializers.ValidationError('Choose a program from the list.')
        return program


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(trim_whitespace=False)
    new_password = serializers.CharField(trim_whitespace=False)
    confirm_password = serializers.CharField(trim_whitespace=False)

    def validate_current_password(self, value):
        if not self.context['request'].user.check_password(value):
            raise serializers.ValidationError('Your current password is incorrect.')
        return value

    def validate(self, attrs):
        if attrs['new_password'] != attrs['confirm_password']:
            raise serializers.ValidationError({'confirm_password': 'Passwords do not match.'})
        try:
            _validate_password(attrs['new_password'], self.context['request'].user)
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({'new_password': exc.detail}) from exc
        return attrs


class ManagedUserSerializer(StudentInfoValidationMixin, serializers.ModelSerializer):
    """Accounts as seen and edited by an Admin."""

    # Checked in StudentInfoValidationMixin, so an older value can be kept as it is.
    year_level = serializers.IntegerField(required=False, allow_null=True)

    full_name = serializers.CharField(read_only=True)
    password = serializers.CharField(write_only=True, required=False, trim_whitespace=False)

    class Meta:
        model = User
        fields = [
            'id', 'email', 'first_name', 'last_name', 'full_name', 'role',
            'classification', 'student_id', 'program', 'year_level', 'phone',
            'can_manage_resources', 'is_active', 'date_joined', 'last_login', 'password',
        ]
        read_only_fields = ['id', 'date_joined', 'last_login', 'is_active']

    def validate_email(self, value):
        return _unique_email(value, self.instance)

    def validate_student_id(self, value):
        return _unique_student_id(self.clean_student_id(value), self.instance)

    def validate(self, attrs):
        instance = self.instance
        role = attrs.get('role', instance.role if instance else User.Role.STUDENT)

        if instance is None and not attrs.get('password'):
            raise serializers.ValidationError({'password': 'A password is required.'})
        if instance is not None:
            attrs.pop('password', None)  # passwords change through set-password only
            request = self.context.get('request')
            if request and instance.pk == request.user.pk and role != instance.role:
                raise serializers.ValidationError({'role': 'You cannot change your own role.'})

        if role == User.Role.STUDENT:
            _require_school_details(attrs, instance)
        else:
            attrs['classification'] = User.Classification.REGULAR
        # Student Assistants are students too, so they keep their student details.
        if role not in (User.Role.STUDENT, User.Role.ASSISTANT):
            attrs['student_id'] = None
            attrs['program'] = ''
            attrs['year_level'] = None
        if role != User.Role.LIBRARIAN:
            attrs['can_manage_resources'] = False

        if attrs.get('password'):
            candidate = User(
                email=attrs.get('email', ''),
                first_name=attrs.get('first_name', ''),
                last_name=attrs.get('last_name', ''),
            )
            try:
                _validate_password(attrs['password'], candidate)
            except serializers.ValidationError as exc:
                raise serializers.ValidationError({'password': exc.detail}) from exc
        return attrs

    def create(self, validated_data):
        password = validated_data.pop('password')
        return User.objects.create_user(password=password, **validated_data)


class SetPasswordSerializer(serializers.Serializer):
    new_password = serializers.CharField(trim_whitespace=False)

    def validate_new_password(self, value):
        return _validate_password(value, self.context.get('target_user'))


class StudentSummarySerializer(serializers.ModelSerializer):
    """Compact student record for pickers and reservation details."""

    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = ['id', 'full_name', 'student_id', 'email', 'program', 'year_level']
        read_only_fields = fields
