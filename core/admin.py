import requests
from django import forms
from django.contrib import admin, messages
from .models import RoomUpdate
from django.urls import path
from django.http import HttpResponseRedirect

def get_bitrix_deals():
    """Exact logic from your successful test script"""
    url = "https://b24-ewhf9n.bitrix24.eu/rest/15/9iu2l3ed5m3iqja7/crm.deal.list"
    payload = {
        "select": ["ID", "TITLE", "CATEGORY_ID"],
        "filter": {">ID": 0} 
    }
    try:

        response = requests.post(url, json=payload, timeout=5)
        data = response.json()
        if 'result' in data:
            return [(str(d['ID']), f"{d['TITLE']} (ID: {d['ID']})") for d in data['result']]
    except Exception as e:
        print(f"Django Bitrix Error: {e}")
    return []

def sync_rooms_from_bitrix():
    url = "https://b24-ewhf9n.bitrix24.eu/rest/15/9iu2l3ed5m3iqja7/crm.item.list"
    payload = {
        "entityTypeId": 1042, 
        "select": ["id", "title", "stageId", "parentId2", "ufCrm30_1753784849443", "ufCrm30_1761125139436", "ufCrm30_1761125168300", "ufCrm9_1771451481879"]
    }
    
    try:
        response = requests.post(url, json=payload)
        data = response.json()
        rooms_from_b24 = data.get('result', {}).get('items', [])
        
        print(f"Fetched {len(rooms_from_b24)} rooms from Bitrix.")

        for room in rooms_from_b24:
            obj, created = RoomUpdate.objects.get_or_create(room_id=room['id'])
            
            raw_date = room.get('ufCrm30_1761125139436')
            clean_date = raw_date[:10] if raw_date else None
            
            raw_date_out = room.get("ufCrm30_1761125168300")
            clean_date_out = raw_date_out[:10] if raw_date_out else None
            obj.room_name = room.get('title', 'N/A')
            obj.target_stage = room.get('stageId', '')
            obj.deal_id = str(room.get('parentId2') or "")
            obj.deal_name = str(room.get('ufCrm30_1753784849443') or "")
            obj.move_date = clean_date 
            obj.move_date_out = clean_date_out
            obj.last_deal_name = str(room.get('ufCrm9_1771451481879') or "")
            
            obj.skip_bitrix = True
            obj.save()
            
            print(f"Successfully Synced: {obj.room_name}")
            
            print(f"FULL API RESPONSE: {response.json()}")
    except Exception as e:
        print(f"Sync failed at room processing: {e}")


class RoomUpdateForm(forms.ModelForm):
    deal_id = forms.ChoiceField(choices=[], required=False, label="Select Deal")

    class Meta:
        model = RoomUpdate
        fields = '__all__'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['deal_id'].choices = [('', '--- No Deal ---')] + get_bitrix_deals()

    def clean(self):
        cleaned_data = super().clean()
        target_stage = cleaned_data.get("target_stage")
        deal_id = cleaned_data.get("deal_id")
        move_date = cleaned_data.get("move_date")
        move_date_out = cleaned_data.get("move_date_out")

        if target_stage == 'DT1042_17:PREPARATION':
            if not deal_id or not move_date:
                raise forms.ValidationError(
                    "To set stage to 'Preparation', you must select a Deal and provide a Move-in Date."
                )
        if target_stage == 'DT1042_17:SUCCESS':
            if not deal_id or not move_date or not move_date_out:
                raise forms.ValidationError(
                    "To set stage to 'Success', you must select a Deal and provide a Move-in Date and Move-out Date."
                )
        
        return cleaned_data


@admin.register(RoomUpdate)
class RoomUpdateAdmin(admin.ModelAdmin):
    form = RoomUpdateForm
    list_display = ('room_id', 'room_name', 'display_deal', 'last_deal_name', 'target_stage', 'move_date', 'move_date_out')
    change_list_template = "admin/room_update_changelist.html"

    def display_deal(self, obj):
        """
        Translates the deal_id (number) into the full text from the dropdown.
        """
        form = self.form()
        choices = form.fields['deal_id'].choices
        
        for val, label in choices:
            if str(val) == str(obj.deal_id):
                return label
        return obj.deal_id 
    
    display_deal.short_description = 'Current Deal'
    def save_model(self, request, obj, form, change):
        if change:
            old_obj = RoomUpdate.objects.get(pk=obj.pk)
            
            if old_obj.deal_id != obj.deal_id:
                choices = form.fields['deal_id'].choices
                
                old_name = "Unknown Name"
                for val, label in choices:
                    if str(val) == str(old_obj.deal_id):
                        old_name = label
                        break
                
                obj.last_deal_name = old_name
                self.message_user(request, f"History Updated: Previous deal was {old_name}", messages.INFO)

        super().save_model(request, obj, form, change)
        

        webhook_url = "https://b24-ewhf9n.bitrix24.eu/rest/15/9iu2l3ed5m3iqja7/crm.item.update"
        
        formatted_date = obj.move_date.isoformat() if obj.move_date else None
        formatted_date_out = obj.move_date.isoformat() if obj.move_date_out else None

        b24_deal_id = int(obj.deal_id) if obj.deal_id and str(obj.deal_id).isdigit() else None
        

        
        payload = {
            "entityTypeId": 1042,
            "id": obj.room_id,
            "fields": {
                "stageId": obj.target_stage,
                "parentId2": b24_deal_id,
                "ufCrm30_1753784849443": b24_deal_id,
                "ufCrm30_1761125139436": formatted_date,
                "ufCrm30_1761125168300": formatted_date_out,
                "ufCrm9_1771451481879": obj.last_deal_name
            }
        }

        try:
            response = requests.post(webhook_url, json=payload, timeout=5)
            if response.status_code == 200:
                self.message_user(request, "Saved locally and pushed to Bitrix.", messages.SUCCESS)
            else:
                self.message_user(request, f"Local save OK, but Bitrix failed: {response.text}", messages.WARNING)
        except Exception as e:
            self.message_user(request, "Bitrix connection error.", messages.ERROR)
    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path('sync-bitrix/', self.admin_site.admin_view(self.sync_view), name='sync-bitrix'),
        ]
        return custom_urls + urls

    def sync_view(self, request):
        """The actual logic triggered by the button"""
        sync_rooms_from_bitrix()
        self.message_user(request, "Successfully synced all rooms from Bitrix24!", messages.SUCCESS)
        return HttpResponseRedirect("../") 