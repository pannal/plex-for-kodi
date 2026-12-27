<control type="label">
    <right>{% if rail_header %}175{% else %}213{% endif %}</right>
    <posy>{{ vscale(35) }}</posy>
    <width>{% if rail_header %}125{% else %}200{% endif %}</width>
    <height>{{ vscale(65) }}</height>
    <font>font12</font>
    <align>right</align>
    <aligny>center</aligny>
    <textcolor>FFFFFFFF</textcolor>
    <label>$INFO[System.Time]</label>
</control>
{% include "includes/header_wordmark.xml.tpl" with wordmark_y=47.5 %}
