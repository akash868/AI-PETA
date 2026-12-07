"""Address / pincode validation shared by the student, teacher and parent
profile updates (app.schemas.user_schema.normalize_address/normalize_pincode).

Run: python test_profile_address_validation.py
"""
from app.schemas.parent_profile_schema import UpdateParentProfileRequest
from app.schemas.student_profile_schema import StudentProfileUpdate
from app.schemas.teacher_profile_schema import TeacherProfileUpdate

SCHEMAS = {
    StudentProfileUpdate: {},
    TeacherProfileUpdate: {},
    UpdateParentProfileRequest: {"relationship_type": "father", "full_name": "Ravi K"},
}

VALID = [
    ({"pincode": "560001"}, "pincode", "560001"),
    ({"pincode": "0123"}, "pincode", "0123"),  # leading zero kept
    ({"pincode": "  "}, "pincode", None),  # blank clears it
    ({"address": "  12,  MG Road / 4th Cross #5 "}, "address", "12, MG Road / 4th Cross #5"),
    ({"address": "Flat 3B, Gandhi Nagar - Chennai"}, "address", "Flat 3B, Gandhi Nagar - Chennai"),
    ({"address": "   "}, "address", None),
    ({"address": "गांधी नगर, दिल्ली"}, "address", "गांधी नगर, दिल्ली"),  # Indic vowel signs
]

INVALID = [
    {"pincode": "123"},
    {"pincode": "12345678901"},
    {"pincode": "56a001"},
    {"pincode": "-1234"},
    {"address": "abc"},
    {"address": "<script>x</script>"},
    {"address": "a" * 256},
    {"address": "Road; DROP TABLE"},
]


def main():
    for schema, base in SCHEMAS.items():
        for data, field, expected in VALID:
            got = getattr(schema(**base, **data), field)
            assert got == expected, (schema.__name__, data, got)
        for data in INVALID:
            try:
                schema(**base, **data)
            except ValueError:
                continue
            raise AssertionError(f"{schema.__name__} accepted {data}")
    print("ok")


if __name__ == "__main__":
    main()
