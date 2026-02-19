from django.db import models
import requests


class RoomUpdate(models.Model):
    STAGE_CHOICES = [
        ('DT1042_17:NEW', 'New Room'),
        ('DT1042_17:PREPARATION', 'Preparation'),
        ('DT1042_17:SUCCESS', 'Atlaisvinta'),
    ]

    room_id = models.IntegerField(help_text="ID of the room (e.g., 49)", unique=True)
    room_name = models.CharField(max_length=255, help_text="Name of the room (e.g., 49)")
    target_stage = models.CharField(max_length=100, choices=STAGE_CHOICES, default='DT1042_17:NEW')
    deal_name = models.CharField(max_length=200, blank=True)
    deal_id = models.CharField(max_length=50, blank=True, null=True)
    last_deal_name = models.CharField(max_length=200, blank=True)
    move_date = models.DateField(blank=True, null=True)
    move_date_out = models.DateField(blank=True, null=True)

    