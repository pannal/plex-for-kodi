{% extends "menu.xml.tpl" %}
{% block menu_headers %}
<zorder>100</zorder>
{% endblock %}
{% block menu %}
    <control type="image" id="110">
        <posx>-44</posx>
        <posy>{{ vscale(-38) }}</posy>
        <width>404</width>
        <height>{{ vscale(146) }}</height>
        <texture border="42">script.plex/drop-shadow.png</texture>
    </control>
    {% include "includes/menu_panel.xml.tpl" with fill_id=111 & border_id=112 & x=-12 & y=vscale(-10) & width=324 & height=vscale(86) %}
    <control type="list" id="250">
        <posx>0</posx>
        <posy>0</posy>
        <width>300</width>
        <height>{{ vscale(924) }}</height>
        {% include "includes/menu_list_nav.xml.tpl" %}
        {# the row as it rests, then focused: brighter, scrolling text on the focus pill #}
        {% for focused, layout, text, scroll, chevron, thumb, accent in ((False, 'itemlayout', 'E6FFFFFF', 0, '$INFO[Window(10000).Property(script.plex.menu.chevron)]', 'E6FFFFFF', '$INFO[Window(10000).Property(script.plex.menu.accent)]'), (True, 'focusedlayout', 'FFFFFFFF', 45, 'FFFFFFFF', 'FFFFFFFF', 'FFFFFFFF')) %}
        <{{ layout }} height="{{ vscale(66) }}">
            {% include "includes/menu_rule.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(divider))" & x=12 & y=0 & width=276 %}
            {% include "includes/menu_rule.xml.tpl" with visible="String.IsEmpty(ListItem.Label)" & x=12 & y=vscale(33) & width=276 %}
            {% if focused %}
            {% include "includes/menu_pill.xml.tpl" with visible="!String.IsEmpty(ListItem.Label)" & x=0 & y=vscale(4) & width=300 & height=vscale(58) & fill="$INFO[Window(10000).Property(script.plex.menu.focus)]" & border="$INFO[Window(10000).Property(script.plex.menu.focus_border)]" %}
            {% endif %}
            {% include "includes/menu_label.xml.tpl" with visible="!String.IsEmpty(ListItem.Label) + String.IsEmpty(ListItem.Property(with.indicator)) + String.IsEmpty(ListItem.Property(toggle)) + String.IsEmpty(ListItem.Property(radio)) + String.IsEmpty(ListItem.Property(has.submenu))" & x=16 & y=0 & width=268 & height=vscale(66) & font="font12" & align="left" & color=text & scroll=scroll & info="ListItem.Label" %}
            {% include "includes/menu_label.xml.tpl" with visible="!String.IsEmpty(ListItem.Label) + [!String.IsEmpty(ListItem.Property(with.indicator)) | !String.IsEmpty(ListItem.Property(toggle)) | !String.IsEmpty(ListItem.Property(radio)) | !String.IsEmpty(ListItem.Property(has.submenu))]" & x=16 & y=0 & width=220 & height=vscale(66) & font="font12" & align="left" & color=text & scroll=scroll & info="ListItem.Label" %}
            <!-- On/Off toggle slider -->
            {% include "includes/menu_toggle.xml.tpl" with x=248 & y=23 & focused=focused & prefix="" %}
            <!-- Radio circle -->
            {% include "includes/menu_radio.xml.tpl" with x=266 & y=24 & focused=focused & check_current=False %}
            <!-- Submenu chevron -->
            {% include "includes/menu_icon.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(has.submenu)) + String.IsEmpty(ListItem.Property(toggle)) + String.IsEmpty(ListItem.Property(radio))" & x=266 & y=24 & size=18 & texture="script.plex/indicators/angle-small-right.png" & diffuse="" & tint=chevron %}
            <!-- Sort arrow / Clear Filter / active indicator when not toggle or radio -->
            {% include "includes/menu_icon.xml.tpl" with visible="String.IsEmpty(ListItem.Property(toggle)) + String.IsEmpty(ListItem.Property(radio)) + String.IsEmpty(ListItem.Property(has.submenu)) + !String.IsEmpty(ListItem.Thumb)" & x=260 & y=21 & size=24 & texture="$INFO[ListItem.Thumb]" & diffuse="" & tint=thumb %}
            {% include "includes/menu_icon.xml.tpl" with visible="String.IsEmpty(ListItem.Property(toggle)) + String.IsEmpty(ListItem.Property(radio)) + !String.IsEmpty(ListItem.Property(has.submenu)) + !String.IsEmpty(ListItem.Thumb)" & x=238 & y=23 & size=20 & texture="$INFO[ListItem.Thumb]" & diffuse="" & tint=accent %}
            {% include "includes/menu_rule.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(separator))" & x=12 & y=vscale(65) & width=276 %}
        </{{ layout }}>
        {% endfor %}
    </control>
    {% include "includes/menu_scrollbar.xml.tpl" with bar_id=1152 & visible="!String.IsEmpty(Window.Property(scroll))" & x=300 & area=36 & inset=2 & height=vscale(924) & list_id=250 %}
{% endblock %}
