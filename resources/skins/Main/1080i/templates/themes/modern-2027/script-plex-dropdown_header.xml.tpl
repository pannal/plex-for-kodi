{% extends "menu.xml.tpl" %}
{% block menu %}
    {% include "includes/menu_header.xml.tpl" with label_x=24 & label_width=592 & font="font20_title" & color="B8FFFFFF" & divider=True %}
    <control type="list" id="250">
        <posx>0</posx>
        <posy>0</posy>
        <width>600</width>
        <height>{{ vscale(528) }}</height>
        {% include "includes/menu_list_nav.xml.tpl" %}
        {# the row as it rests, then focused: brighter, scrolling text on the focus pill #}
        {% for focused, layout, text, scroll, chevron, thumb, heading in ((False, 'itemlayout', 'E6FFFFFF', 0, '$INFO[Window(10000).Property(script.plex.menu.chevron)]', 'E6FFFFFF', '99FFFFFF'), (True, 'focusedlayout', 'FFFFFFFF', 45, 'FFFFFFFF', 'FFFFFFFF', 'B8FFFFFF')) %}
        <{{ layout }} height="{{ vscale(66) }}">
            {% include "includes/menu_rule.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(divider))" & x=12 & y=0 & width=576 %}
            {% include "includes/menu_rule.xml.tpl" with visible="String.IsEmpty(ListItem.Label)" & x=12 & y=vscale(33) & width=576 %}
            {% if focused %}
            <!-- Normal focused pill -->
            {% include "includes/menu_pill.xml.tpl" with visible="!String.IsEmpty(ListItem.Label) + String.IsEmpty(ListItem.Property(moving))" & x=0 & y=vscale(4) & width=600 & height=vscale(58) & fill="$INFO[Window(10000).Property(script.plex.menu.focus)]" & border="$INFO[Window(10000).Property(script.plex.menu.focus_border)]" %}
            <!-- Moving state pill -->
            {% include "includes/menu_pill.xml.tpl" with visible="!String.IsEmpty(ListItem.Label) + !String.IsEmpty(ListItem.Property(moving))" & x=0 & y=vscale(4) & width=600 & height=vscale(58) & fill="CC555555" & border="66FFFFFF" %}
            {% endif %}
            <!-- Modern toggle/radio row -->
            <control type="group">
                <visible>!String.IsEmpty(ListItem.Property(toggle)) | !String.IsEmpty(ListItem.Property(radio))</visible>
                {% include "includes/menu_label.xml.tpl" with visible="" & x=20 & y=0 & width=510 & height=vscale(66) & font="font12" & align="left" & color=text & scroll=scroll & info="ListItem.Label" %}
                {% include "includes/menu_toggle.xml.tpl" with x=548 & y=23 & focused=focused & prefix="" %}
                {% include "includes/menu_radio.xml.tpl" with x=566 & y=24 & focused=focused & check_current=False %}
            </control>
            <!-- Plain / aligned label when not toggle/radio/indicator -->
            {% include "includes/menu_label.xml.tpl" with visible="String.IsEmpty(ListItem.Property(toggle)) + String.IsEmpty(ListItem.Property(radio)) + String.IsEmpty(ListItem.Property(with.indicator)) + String.IsEqual(ListItem.Property(align),center)" & x=16 & y=0 & width=568 & height=vscale(66) & font="font12" & align="center" & color=text & scroll=scroll & info="ListItem.Label" %}
            {% include "includes/menu_label.xml.tpl" with visible="String.IsEmpty(ListItem.Property(toggle)) + String.IsEmpty(ListItem.Property(radio)) + String.IsEmpty(ListItem.Property(with.indicator)) + String.IsEqual(ListItem.Property(align),left)" & x=20 & y=0 & width=540 & height=vscale(66) & font="font12" & align="left" & color=text & scroll=scroll & info="ListItem.Label" %}
            {% include "includes/menu_icon.xml.tpl" with visible="String.IsEmpty(ListItem.Property(toggle)) + String.IsEmpty(ListItem.Property(radio)) + String.IsEmpty(ListItem.Property(with.indicator)) + !String.IsEmpty(ListItem.Property(has.submenu))" & x=566 & y=24 & size=18 & texture="script.plex/indicators/angle-small-right.png" & diffuse="" & tint=chevron %}
            <control type="group">
                <visible>String.IsEmpty(ListItem.Property(toggle)) + String.IsEmpty(ListItem.Property(radio)) + !String.IsEmpty(ListItem.Property(with.indicator)) + String.IsEmpty(ListItem.Property(indicator.right))</visible>
                {% include "includes/menu_label.xml.tpl" with visible="String.IsEmpty(ListItem.Property(has.submenu))" & x=60 & y=0 & width=520 & height=vscale(66) & font="font12" & align="left" & color=text & scroll=scroll & info="ListItem.Label" %}
                {% include "includes/menu_label.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(has.submenu))" & x=60 & y=0 & width=490 & height=vscale(66) & font="font12" & align="left" & color=text & scroll=scroll & info="ListItem.Label" %}
                {% include "includes/menu_icon.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(has.submenu))" & x=566 & y=24 & size=18 & texture="script.plex/indicators/angle-small-right.png" & diffuse="" & tint=chevron %}
                {% include "includes/menu_icon.xml.tpl" with visible="" & x=20 & y=20 & size=26 & texture="$INFO[ListItem.Thumb]" & diffuse=thumb & tint="" %}
            </control>
            <!-- Indicator on the right (indicator_right, e.g. headings/inset/dim rows) -->
            <control type="group">
                <visible>String.IsEmpty(ListItem.Property(toggle)) + String.IsEmpty(ListItem.Property(radio)) + !String.IsEmpty(ListItem.Property(indicator.right))</visible>
                {% include "includes/menu_label.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(heading))" & x=20 & y=0 & width=560 & height=vscale(66) & font="font10" & align="left" & color=heading & scroll=0 & info="ListItem.Label" %}
                {% include "includes/menu_label.xml.tpl" with visible="String.IsEmpty(ListItem.Property(heading)) + String.IsEmpty(ListItem.Property(inset))" & x=20 & y=0 & width=510 & height=vscale(66) & font="font12" & align="left" & color=text & scroll=scroll & info="ListItem.Label" %}
                {% include "includes/menu_label.xml.tpl" with visible="String.IsEmpty(ListItem.Property(heading)) + !String.IsEmpty(ListItem.Property(inset))" & x=50 & y=0 & width=480 & height=vscale(66) & font="font12" & align="left" & color=text & scroll=scroll & info="ListItem.Label" %}
                {% include "includes/menu_icon.xml.tpl" with visible="String.IsEmpty(ListItem.Property(heading)) + String.IsEmpty(ListItem.Property(indicator.dim))" & x=554 & y=20 & size=26 & texture="$INFO[ListItem.Thumb]" & diffuse=thumb & tint="" %}
                {% include "includes/menu_icon.xml.tpl" with visible="String.IsEmpty(ListItem.Property(heading)) + !String.IsEmpty(ListItem.Property(indicator.dim))" & x=554 & y=20 & size=26 & texture="$INFO[ListItem.Thumb]" & diffuse="66FFFFFF" & tint="" %}
            </control>
            {% include "includes/menu_rule.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(separator))" & x=12 & y=vscale(65) & width=576 %}
        </{{ layout }}>
        {% endfor %}
    </control>
    <!-- 14 rows high: it only shows when there are more than 14 options (Window.Property(scroll)),
         and then the list is always at its 14-row maximum. Kodi can't hand a scrollbar to Python,
         so it can't follow the list's height from there as the list does. -->
    {% include "includes/menu_scrollbar.xml.tpl" with bar_id=1152 & visible="!String.IsEmpty(Window.Property(scroll))" & x=600 & area=50 & inset=4 & height=vscale(924) & list_id=250 %}
{% endblock %}
