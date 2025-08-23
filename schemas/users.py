from marshmallow import Schema, fields, validates, ValidationError

class CreateUserSchema(Schema):
    name = fields.Str(required=True)

    @validates("name")
    def _name(self, v, **kwargs):   # <- accept **kwargs to avoid TypeError
        if not v or not v.strip():
            raise ValidationError("name_required")
