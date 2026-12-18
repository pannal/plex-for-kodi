{% if sidebar_search_id or sidebar_has_tabs %}
<onright condition="Control.IsVisible(320) + [!String.IsEmpty(Window.Property(no.content)) | !String.IsEmpty(Window.Property(no.content.filtered))]">320</onright>
{% endif %}
{# Home clears hub.focus on section change. Target the first visible row directly
   in that case, since group 50 remembers its last focused descendant. #}
{% if sidebar_search_id %}
{% for i in range(core.hub_count) %}
<onright condition="!Integer.IsGreater(Window.Property(hub.focus),0) + Control.IsVisible({{ i + 500 }})">{{ i + 400 }}</onright>
{% endfor %}
{% endif %}
<onright>50</onright>
