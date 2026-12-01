from django import template

register = template.Library()


@register.filter
def business_sections(app):
    """Group only the model links supplied by Django for this staff user."""
    if app["app_label"] != "club":
        return [(app["name"], app["models"])]

    sections = {
        "活动与评审": ("Entry", "Participation", "RequestNote"),
        "成员与组织": ("Profile", "Term", "AssociationContact"),
        "财务与审计": ("Finance", "Audit"),
    }
    models = {model["object_name"]: model for model in app["models"]}
    result = []
    for title, names in sections.items():
        visible = [models.pop(name) for name in names if name in models]
        if visible:
            result.append((title, visible))
    if models:
        result.append((app["name"], list(models.values())))
    return result
