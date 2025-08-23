from marshmallow import Schema, fields, validates, ValidationError, validates_schema

class PostMessageSchema(Schema):
    sender        = fields.Str(required=True)
    receiver      = fields.Str(required=True)
    session_label = fields.Str(required=True)
    plaintext     = fields.Str(required=True)
    caesar_key    = fields.Integer(required=False, allow_none=True)
    private_d     = fields.Integer(required=False, allow_none=True)

    @validates("sender")
    def _sender(self, v, **kwargs):
        if not v or not v.strip():
            raise ValidationError("sender_required")

    @validates("receiver")
    def _receiver(self, v, **kwargs):
        if not v or not v.strip():
            raise ValidationError("receiver_required")

    @validates("session_label")
    def _label(self, v, **kwargs):
        if not v or not v.strip():
            raise ValidationError("session_label_required")

    @validates("plaintext")
    def _plaintext(self, v, **kwargs):
        if v is None or v == "":
            raise ValidationError("plaintext_required")

    # Optional: enforce "either caesar_key OR private_d" at schema level
    @validates_schema
    def _either_key_or_d(self, data, **kwargs):
        if data.get("caesar_key") is None and data.get("private_d") is None:
            raise ValidationError(
                {"caesar_key": ["required if private_d is missing"],
                 "private_d": ["required if caesar_key is missing"]}
            )
