# home/models.py (FIXED VERSION)
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone
from django.core.validators import RegexValidator
import uuid


class CustomUserManager(BaseUserManager):
    """
    Custom user manager for the phone financing platform.
    Handles user creation with email as the unique identifier.
    """
    
    def create_user(self, email, password=None, **extra_fields):
        """
        Create and save a regular user with the given email and password.
        """
        if not email:
            raise ValueError('Users must have an email address')
        
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user
    
    def create_superuser(self, email, password=None, **extra_fields):
        """
        Create and save a superuser with the given email and password.
        """
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)
        extra_fields.setdefault('role', CustomUser.ADMIN)
        
        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True')
        
        return self.create_user(email, password, **extra_fields)
    
    def get_by_natural_key(self, email):
        """
        Allow authentication using email.
        """
        return self.get(email=email)


class CustomUser(AbstractBaseUser, PermissionsMixin):
    """
    Custom user model for the phone financing platform.
    Uses email as the primary authentication field.
    Includes role-based access control for different user types.
    """
    
    # User Roles
    SALESPERSON = 'salesperson'
    STORE_MANAGER = 'store_manager'
    GLOBAL_MANAGER = 'global_manager'
    FINANCIAL_MANAGER = 'financial_manager'
    SALES_ADVISOR = 'sales_advisor'
    ADMIN = 'admin'
    
    ROLE_CHOICES = [
        (SALESPERSON, 'Salesperson'),
        (STORE_MANAGER, 'Store Manager'),
        (GLOBAL_MANAGER, 'Global Manager'),
        (FINANCIAL_MANAGER, 'Financial Manager'),
        (SALES_ADVISOR, 'Sales Advisor'),
        (ADMIN, 'Administrator'),
    ]
    
    # Phone number validator
    phone_regex = RegexValidator(
        regex=r'^\+?1?\d{9,15}$',
        message="Phone number must be entered in the format: '+999999999'. Up to 15 digits allowed."
    )
    
    
    email = models.EmailField(
        verbose_name='email address',
        max_length=255,
        unique=True,
        db_index=True,
    )
    username = models.CharField(
        max_length=150,
        unique=True,
        blank=True,
        null=True,
        help_text='Optional username. Email will be used for login if not provided.'
    )
    
    # Personal Information
    first_name = models.CharField(max_length=150, blank=True)
    last_name = models.CharField(max_length=150, blank=True)
    phone = models.CharField(
        validators=[phone_regex],
        max_length=17,
        blank=True,
        null=True,
        help_text='Contact phone number'
    )
    phone_number = models.CharField(  # Added for backward compatibility
        validators=[phone_regex],
        max_length=17,
        blank=True,
        null=True,
        help_text='Contact phone number (alternative field)'
    )
    profile_picture = models.ImageField(
        upload_to='profile_pictures/',
        blank=True,
        null=True
    )
    
    # Role and Permissions
    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
        default=SALESPERSON,
        help_text='User role in the system'
    )
    
    # Store Assignment
    # store_id = models.CharField(
    #     max_length=50,
    #     blank=True,
    #     null=True,
    #     help_text='Associated store ID for salespeople and managers'
    # )
    
    store = models.ForeignKey(
        'store.Store',  # Use string reference to avoid circular import
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='employeess',
        
    )
    # Status Fields
    is_active = models.BooleanField(
        default=True,
        help_text='Designates whether this user should be treated as active.'
    )
    is_staff = models.BooleanField(
        default=False,
        help_text='Designates whether the user can log into admin site.'
    )
    is_verified = models.BooleanField(
        default=False,
        help_text='Designates whether the user has verified their email.'
    )
    
    # Timestamps
    date_joined = models.DateTimeField(default=timezone.now)
    last_login = models.DateTimeField(blank=True, null=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    # Additional Fields
    employee_id = models.CharField(
        max_length=50,
        unique=True,
        blank=True,
        null=True,
        help_text='Unique employee identification number'
    )
    commission_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0.00,
        help_text='Commission rate for salespeople (percentage)'
    )
    
    # FIX: Add related_name to avoid conflicts with default User model
    groups = models.ManyToManyField(
        'auth.Group',
        verbose_name='groups',
        blank=True,
        help_text='The groups this user belongs to.',
        related_name='customuser_set',  # Changed from default 'user_set'
        related_query_name='customuser',
    )
    user_permissions = models.ManyToManyField(
        'auth.Permission',
        verbose_name='user permissions',
        blank=True,
        help_text='Specific permissions for this user.',
        related_name='customuser_set',  # Changed from default 'user_set'
        related_query_name='customuser',
    )
    
    # Manager Configuration
    objects = CustomUserManager()
    
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['first_name', 'last_name']
    
    class Meta:
        db_table = 'custom_users'
        verbose_name = 'user'
        verbose_name_plural = 'users'
        ordering = ['-date_joined']
        indexes = [
            models.Index(fields=['email']),
            models.Index(fields=['role']),
            models.Index(fields=['store_id']),
            models.Index(fields=['is_active']),
        ]
    
    def __str__(self):
        return f"{self.get_full_name()} ({self.email})"
    
    def get_full_name(self):
        """
        Return the first_name plus the last_name, with a space in between.
        """
        full_name = f"{self.first_name} {self.last_name}".strip()
        return full_name or self.email
    
    def get_short_name(self):
        """
        Return the short name for the user.
        """
        return self.first_name or self.email.split('@')[0]
    
    # Role Check Methods
    def is_salesperson(self):
        """Check if user is a salesperson."""
        return self.role == self.SALESPERSON
    
    def is_store_manager(self):
        """Check if user is a store manager."""
        return self.role == self.STORE_MANAGER
    
    def is_global_manager(self):
        """Check if user is a global manager."""
        return self.role == self.GLOBAL_MANAGER
    
    def is_financial_manager(self):
        """Check if user is a financial manager."""
        return self.role == self.FINANCIAL_MANAGER
    
    def is_sales_advisor(self):
        """Check if user is a sales advisor."""
        return self.role == self.SALES_ADVISOR
    
    def is_admin_user(self):
        """Check if user is an administrator."""
        return self.role == self.ADMIN
    
    def can_approve_applications(self):
        """
        Check if user has permission to approve credit applications.
        """
        return self.role in [
            self.STORE_MANAGER,
            self.GLOBAL_MANAGER,
            self.FINANCIAL_MANAGER,
            self.ADMIN
        ]
    
    def can_manage_store(self):
        """
        Check if user can manage store operations.
        """
        return self.role in [
            self.STORE_MANAGER,
            self.GLOBAL_MANAGER,
            self.ADMIN
        ]
    
    def can_view_all_stores(self):
        """
        Check if user can view all stores data.
        """
        return self.role in [
            self.GLOBAL_MANAGER,
            self.FINANCIAL_MANAGER,
            self.ADMIN
        ]
    
    def can_configure_system(self):
        """
        Check if user can configure system settings.
        """
        return self.role in [
            self.FINANCIAL_MANAGER,
            self.ADMIN
        ]
    
    def get_accessible_stores(self):
        """
        Get list of stores this user can access.
        """
        if self.can_view_all_stores():
            return None  # All stores
        elif self.store_id:
            return [self.store_id]
        return []
    
    def save(self, *args, **kwargs):
        """
        Override save to auto-generate username from email if not provided.
        """
        if kwargs.get('raw'):
            super().save(*args, **kwargs)
            return

        if not self.username:
            base_username = self.email.split('@')[0]
            username = base_username
            counter = 1
            while self.__class__.objects.filter(username=username).exists():
                username = f"{base_username}{counter}"
                counter += 1
            self.username = username
        
        # Sync phone and phone_number fields
        if self.phone and not self.phone_number:
            self.phone_number = self.phone
        elif self.phone_number and not self.phone:
            self.phone = self.phone_number
        
        # Auto-assign is_staff for certain roles
        if self.role in [self.ADMIN, self.FINANCIAL_MANAGER, self.GLOBAL_MANAGER]:
            self.is_staff = True
        
        # Check if store changed to update store_manager relation
        old_store = None
        if self.pk:
            try:
                old_instance = self.__class__.objects.get(pk=self.pk)
                old_store = old_instance.store
            except self.__class__.DoesNotExist:
                pass

        super().save(*args, **kwargs)

        # Sync store_manager on Store
        if self.role == self.STORE_MANAGER:
            # Local import to avoid circular dependency
            from store.models import Store
            
            # If store changed, clear store_manager on the old store
            if old_store and old_store != self.store:
                if getattr(old_store, 'store_manager', None) == self:
                    old_store.store_manager = None
                    old_store.save(update_fields=['store_manager'])
            
            # Set store_manager on the new store
            if self.store:
                store = self.store
                if getattr(store, 'store_manager', None) != self:
                    # Clean up old manager from this store if any
                    current_mgr = getattr(store, 'store_manager', None)
                    if current_mgr and current_mgr != self:
                        current_mgr.store = None
                        current_mgr.save(update_fields=['store'])
                    
                    store.store_manager = self
                    store.save(update_fields=['store_manager'])
        else:
            # If role changed from store_manager, clear managed_store
            if old_store and getattr(old_store, 'store_manager', None) == self:
                old_store.store_manager = None
                old_store.save(update_fields=['store_manager'])




