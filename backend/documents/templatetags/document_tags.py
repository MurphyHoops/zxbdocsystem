from django import template

register = template.Library()

@register.filter
def split(value, arg):
    """
    Split a string into a list using the provided delimiter
    """
    if not value:
        return []
    return value.split(arg)

@register.filter
def contains(value, item):
    """
    检查列表或字符串是否包含指定项
    用法：{{ list|contains:item }}
    """
    return item in value 