from django.db import models
from django.utils import timezone
from finance.models import FinancePlan
from products.models import ProductModel, Brand
from customer.models import Customer

class DeviceEnrollmentCustomer(models.Model):
    """
    Manages device enrollment and locking system integration.
    
    Integrations:
    - Samsung KNOX for Samsung devices
    - Equality for other Android devices
    """
    
    ENROLLMENT_STATUS_CHOICES = [
        ('NOT_STARTED', 'Not Started'),
        ('QR_GENERATED', 'QR Code Generated'),
        ('IN_PROGRESS', 'In Progress'),
        ('COMPLETED', 'Completed'),
        ('FAILED', 'Failed'),
    ]
    
    LOCKING_SYSTEM_CHOICES = [
        ('KNOX', 'Samsung KNOX'),
        ('EQUALITY', 'Equality'),
        ('NONE', 'None'),
    ]

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE)
    
    finance_plan = models.OneToOneField(
        FinancePlan,
        on_delete=models.CASCADE,
        related_name='device_enrollment_customer'
    )
    
    # Device Information
    imei = models.CharField(max_length=20, unique=True)
    device_brand_name = models.CharField(
        max_length=100,
        help_text="Brand name from ProductModel (e.g., Samsung, Apple, Xiaomi)"
    )
    device_model = models.ForeignKey(
        ProductModel, 
        on_delete=models.DO_NOTHING,
        help_text="Auto-populated from FinancePlan"
    )
    
    # Enrollment Process
    enrollment_status = models.CharField(
        max_length=20,
        choices=ENROLLMENT_STATUS_CHOICES,
        default='NOT_STARTED'
    )
    enrollment_qr_code = models.TextField(
        null=True,
        blank=True,
        help_text="QR code for device enrollment"
    )
    enrollment_link = models.URLField(null=True, blank=True)
    
    # Locking System Integration
    locking_system = models.CharField(
        max_length=20,
        choices=LOCKING_SYSTEM_CHOICES,
        default='NONE'
    )
    locking_system_id = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        help_text="Reference ID from KNOX or Equality"
    )
    is_locked = models.BooleanField(default=False)
    lock_applied_at = models.DateTimeField(null=True, blank=True)
    
    # Verification
    imei_verified = models.BooleanField(default=False)
    device_has_internet = models.BooleanField(
        default=False,
        help_text="Device must have internet to complete enrollment"
    )
    
    enrollment_completed_at = models.DateTimeField(null=True, blank=True)
    enrollment_failed_reason = models.TextField(null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'device_enrollment_customer'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['imei']),
            models.Index(fields=['enrollment_status']),
            models.Index(fields=['finance_plan']),
            models.Index(fields=['customer']),
        ]
    
    def __str__(self):
        return f"Enrollment for IMEI {self.imei} - {self.enrollment_status}"
    
    def determine_locking_system(self):
        """Determine which locking system to use based on device brand"""
        brand_lower = self.device_brand_name.lower()
        
        if 'samsung' in brand_lower:
            self.locking_system = 'KNOX'
        elif 'apple' in brand_lower or 'iphone' in brand_lower or 'ipad' in brand_lower:
            # Apple devices typically don't use these systems
            self.locking_system = 'NONE'
        else:
            # All other Android devices
            self.locking_system = 'EQUALITY'
        
        return self.locking_system
    
    def save(self, *args, **kwargs):
        if kwargs.get('raw'):
            return super().save(*args, **kwargs)
        # Auto-determine locking system when creating
        if not self.pk:  # Only on creation
            self.determine_locking_system()
        
        super().save(*args, **kwargs)


class TrustonicUploadRecord(models.Model):
    """
    Stores summary of device upload batch request & response from Trustonic API.
    """
    upload_id = models.CharField(max_length=100, db_index=True, help_text="Upload ID from Trustonic")
    tenant_name = models.CharField(max_length=150, null=True, blank=True)
    upload_channel = models.CharField(max_length=50, default="API")
    upload_status = models.CharField(max_length=50, default="COMPLETED", help_text="COMPLETED, FAILED, PROCESSING")
    total_device_count = models.IntegerField(default=0)
    valid_device_count = models.IntegerField(default=0)
    invalid_device_count = models.IntegerField(default=0)
    raw_response = models.JSONField(null=True, blank=True, help_text="Full raw response payload from Trustonic")
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'trustonic_upload_record'
        ordering = ['-created_at']

    def __str__(self):
        return f"UploadRecord #{self.upload_id} - {self.upload_status}"


class TrustonicUploadDeviceItem(models.Model):
    """
    Stores individual device upload status items returned in deviceList response.
    """
    upload_record = models.ForeignKey(
        TrustonicUploadRecord,
        on_delete=models.CASCADE,
        related_name='device_items',
        null=True,
        blank=True
    )
    upload_id = models.CharField(max_length=100, null=True, blank=True, db_index=True)
    device_uid = models.CharField(max_length=50, db_index=True, help_text="Device UID / IMEI (e.g. 350385915730734)")
    upload_status = models.CharField(max_length=50, default="FAILED", help_text="FAILED, SUCCESS, etc.")
    service_name = models.CharField(max_length=50, default="POSTPAID")
    service_status = models.CharField(max_length=50, default="FAILED")
    result_code = models.CharField(max_length=100, null=True, blank=True, help_text="e.g. ERR_DEVICE_UID_ARCHIVED")
    result_message = models.TextField(null=True, blank=True)
    userpanama_id = models.CharField(
        max_length=50, 
        null=True, 
        blank=True, 
        db_index=True, 
        help_text="Cedula / Panama ID of the customer associated with the upload"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'trustonic_upload_device_item'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['device_uid']),
            models.Index(fields=['upload_id']),
            models.Index(fields=['upload_status']),
            models.Index(fields=['userpanama_id']),
        ]

    def __str__(self):
        return f"DeviceItem {self.device_uid} - {self.upload_status} ({self.result_code})"


class YuppyConfiguration(models.Model):
    """
    Stores Yuppy Integration credentials & security parameters.
    """
    codigo_semilla = models.CharField(
        max_length=255,
        default="XHGUS-20144086",
        help_text="Código de semilla (Seed Code)"
    )
    clave_secreta = models.CharField(
        max_length=500,
        default="WVBfMUM2MUI1NTQtMzlBQi0zNDNFLTk1NDQtNEI5MjA4RkVDQjU2",
        help_text="Clave secreta (Secret Key)"
    )
    api_key = models.CharField(
        max_length=255,
        default="WLSZJ-08492400",
        help_text="API Key"
    )
    base_url = models.CharField(
        max_length=500,
        default="https://api-comecom-uat.yappycloud.com",
        help_text="Yappy API Base URL (e.g. https://api-comecom-uat.yappycloud.com)"
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'yuppy_configuration'
        verbose_name = 'Yuppy Configuration'
        verbose_name_plural = 'Yuppy Configurations'

    def __str__(self):
        return f"Yuppy Configuration ({self.codigo_semilla})"