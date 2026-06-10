from rest_framework import serializers


class FuelRouteRequestSerializer(serializers.Serializer):
    start_location = serializers.CharField(
        max_length=255,
        help_text="USA address/city or 'latitude,longitude'.",
    )
    finish_location = serializers.CharField(
        max_length=255,
        help_text="USA address/city or 'latitude,longitude'.",
    )

    def validate(self, attrs: dict) -> dict:
        if attrs["start_location"].strip() == attrs["finish_location"].strip():
            raise serializers.ValidationError(
                "start_location and finish_location must be different."
            )
        return attrs
