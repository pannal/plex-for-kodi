{% extends "base.xml.tpl" %}
{% block window_animation %}{% include "includes/dialog_close_fade.xml.tpl" %}{% endblock %}
{% block backgroundcolor %}{% endblock %}
{% block controls %}
<!-- Full-height right-edge translucent slide-out drawer for MediaDetailsDialog (info.py).
     Uses the active host menu.* palette (menu.surface fill, 1px left-edge menu.border hairline,
     left-edge drop shadow) with zero full-screen dim, gated on initialized, and Visible/WindowClose
     slide animations gated on core.panel_crossfade. -->
<control type="group" id="200">
{% include "includes/drawer_panel.xml.tpl" %}
    {% include "includes/dlg_title.xml.tpl" with prop="heading" %}
    {% include "includes/menu_rule.xml.tpl" with visible="" & x=24 & y=vscale(66) & width=592 %}
    <control type="textbox">
        <posx>25</posx>
        <posy>{{ vscale(82) }}</posy>
        <pagecontrol>101</pagecontrol>
        <width>585</width>
        <height>{{ vscale(970) }}</height>
        <font>font10</font>
        <align>left</align>
        <textcolor>FFDDDDDD</textcolor>
        <label>$INFO[Window.Property(info)]</label>
    </control>
    <control type="group">
        <posx>0</posx>
        <posy>{{ vscale(82) }}</posy>
        {% include "includes/menu_scrollbar.xml.tpl" with bar_id=101 & visible="true" & x=616 & area=36 & inset=4 & height=vscale(970) & list_id="noop" %}
    </control>
</control>
{% endblock controls %}
