from marshmallow import Schema, fields, validates, ValidationError

class CreateSessionSchema(Schema):
    from_user = fields.Str(required=True)
    to_user   = fields.Str(required=True)
    label     = fields.Str(required=True)

    @validates("from_user")
    def _from_user(self, v, **kwargs):
        if not v or not v.strip():
            raise ValidationError("from_user_required")

    @validates("to_user")
    def _to_user(self, v, **kwargs):
        if not v or not v.strip():
            raise ValidationError("to_user_required")

    @validates("label")
    def _label(self, v, **kwargs):
        if not v or not v.strip():
            raise ValidationError("label_required")
