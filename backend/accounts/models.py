from django.contrib.auth.models import User
from django.db import models


class Profile(models.Model):
    """Extends the default User with KYC, address and contact details."""
    GENDER_CHOICES = [('M', 'Male'), ('F', 'Female'), ('O', 'Other')]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')

    profile_picture = models.ImageField(upload_to='profile_pics/', blank=True, null=True)
    gender = models.CharField(max_length=1, choices=GENDER_CHOICES, blank=True, default='O')
    date_of_birth = models.DateField(blank=True, null=True)

    phone_number = models.CharField(max_length=15, blank=True, null=True, help_text="10-digit mobile number")
    address = models.TextField(blank=True, null=True, help_text="Full address for communication")
    city = models.CharField(max_length=100, blank=True, null=True)
    state = models.CharField(max_length=100, blank=True, null=True)
    pincode = models.CharField(max_length=6, blank=True, null=True, default='000000')

    aadhar_number = models.CharField(max_length=12, blank=True, null=True)
    pan_number = models.CharField(max_length=10, blank=True, null=True)
    is_kyc_verified = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.user.username}'s Profile"


class Agent(models.Model):
    """A local point-of-sale agent."""
    name = models.CharField(max_length=100)
    photo = models.ImageField(upload_to='agent_photos/', default='agent_photos/default_agent.png')

    location = models.CharField(max_length=100, help_text="City or District (e.g., Pune)")
    state = models.CharField(max_length=50, default="Maharashtra", help_text="State (e.g. Maharashtra)")
    specialization = models.CharField(max_length=100, default="General Insurance", help_text="Main expertise (e.g. Crop, Health)")

    languages = models.CharField(max_length=200, help_text="Comma separated (e.g., Hindi, Marathi)")
    phone_number = models.CharField(max_length=15)
    experience_years = models.IntegerField(default=1)

    is_verified = models.BooleanField(default=True)
    rating = models.DecimalField(max_digits=3, decimal_places=1, default=4.5)
    is_active = models.BooleanField(default=True)

    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

    def __str__(self):
        return f"{self.name} - {self.location}"
