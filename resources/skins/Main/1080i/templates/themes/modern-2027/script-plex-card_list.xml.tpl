{% extends "menu.xml.tpl" %}
{% block menu %}
    <!-- Modern (2027) card list (dropdown.CardListDialog: Libraries picker, Manage Hubs):
         Zero full-screen dim; GPU-tinted translucent panel surface + hairline border, borderless unfocused rows,
         focused row pill, GPU-tinted On/Off toggle slider when ListItem.Property(toggle) is set (Manage Hubs)
         or pin icon when empty (Libraries picker), and Move arrows with picker.column (open/pin/move) focus. -->
    {% include "includes/menu_header.xml.tpl" with label_x=28 & label_width=584 & font="font25_title" & color="CCFFFFFF" & divider=False %}
    {% for list_id, bar_id, row_height, card_height, list_height, icon_y, toggle_y, shown in ((250, 1152, 61, 55, 793, 17.5, 20.5, 'String.IsEmpty(Window.Property(tall))'), (251, 1153, 84, 78, 756, 29, 32, '!String.IsEmpty(Window.Property(tall))')) %}
    <control type="list" id="{{ list_id }}">
        <visible>{{ shown }}</visible>
        <posx>0</posx>
        <posy>0</posy>
        <width>600</width>
        <height>{{ list_height|vscale }}</height>
        <!-- Left/Right choose a column (CardListDialog.onAction()), never leave the list -->
        <onleft>noop</onleft>
        <onright>noop</onright>
        <onup>noop</onup>
        <ondown>noop</ondown>
        <scrolltime>200</scrolltime>
        <orientation>vertical</orientation>
        <pagecontrol>{{ bar_id }}</pagecontrol>
        {# the row as it rests, then focused: brighter text and the pill of the focused column #}
        {% for focused, layout, text, subtitle in ((False, 'itemlayout', 'E6FFFFFF', '99FFFFFF'), (True, 'focusedlayout', 'FFFFFFFF', 'FFFFFFFF')) %}
        <{{ layout }} height="{{ row_height|vscale }}">
            {% include "includes/menu_rule.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(separator))" & x=12 & y=(row_height - 1)|vscale & width=576 %}
            {% if focused %}
            <!-- Full-width focused pill on plain action rows (Reset order, Refresh Hub List, Reset to Default) -->
            {% include "includes/menu_pill.xml.tpl" with visible="String.IsEmpty(ListItem.Property(buttons))" & x=0 & y=vscale(3) & width=600 & height=card_height|vscale & fill="$INFO[Window(10000).Property(script.plex.menu.focus)]" & border="$INFO[Window(10000).Property(script.plex.menu.focus_border)]" %}
            <!-- Column-focused pills on multi-column rows -->
            {% include "includes/menu_pill.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(buttons)) + String.IsEmpty(ListItem.Property(single)) + String.IsEqual(Window.Property(picker.column),open) + String.IsEmpty(ListItem.Property(moving))" & x=0 & y=vscale(3) & width=472 & height=card_height|vscale & fill="$INFO[Window(10000).Property(script.plex.menu.focus)]" & border="$INFO[Window(10000).Property(script.plex.menu.focus_border)]" %}
            {% include "includes/menu_pill.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(buttons)) + String.IsEmpty(ListItem.Property(single)) + !String.IsEqual(Window.Property(picker.column),open) + String.IsEmpty(ListItem.Property(moving))" & x=0 & y=vscale(3) & width=472 & height=card_height|vscale & fill="20FFFFFF" & border="" %}
            {% include "includes/menu_pill.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(single)) + String.IsEqual(Window.Property(picker.column),open) + String.IsEmpty(ListItem.Property(moving))" & x=0 & y=vscale(3) & width=536 & height=card_height|vscale & fill="$INFO[Window(10000).Property(script.plex.menu.focus)]" & border="$INFO[Window(10000).Property(script.plex.menu.focus_border)]" %}
            {% include "includes/menu_pill.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(single)) + !String.IsEqual(Window.Property(picker.column),open) + String.IsEmpty(ListItem.Property(moving))" & x=0 & y=vscale(3) & width=536 & height=card_height|vscale & fill="20FFFFFF" & border="" %}
            {% include "includes/menu_pill.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(buttons)) + String.IsEmpty(ListItem.Property(single)) + String.IsEqual(Window.Property(picker.column),pin) + String.IsEmpty(ListItem.Property(moving))" & x=480 & y=vscale(3) & width=56 & height=card_height|vscale & fill="$INFO[Window(10000).Property(script.plex.menu.focus)]" & border="$INFO[Window(10000).Property(script.plex.menu.focus_border)]" %}
            {% include "includes/menu_pill.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(single)) + String.IsEqual(Window.Property(picker.column),pin) + String.IsEmpty(ListItem.Property(moving))" & x=544 & y=vscale(3) & width=56 & height=card_height|vscale & fill="$INFO[Window(10000).Property(script.plex.menu.focus)]" & border="$INFO[Window(10000).Property(script.plex.menu.focus_border)]" %}
            {% include "includes/menu_pill.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(buttons)) + String.IsEmpty(ListItem.Property(single)) + String.IsEqual(Window.Property(picker.column),move) + String.IsEmpty(ListItem.Property(moving))" & x=544 & y=vscale(3) & width=56 & height=card_height|vscale & fill="$INFO[Window(10000).Property(script.plex.menu.focus)]" & border="$INFO[Window(10000).Property(script.plex.menu.focus_border)]" %}
            <!-- Picked up to move: full-row lifted highlight -->
            {% include "includes/menu_pill.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(buttons)) + !String.IsEmpty(ListItem.Property(moving))" & x=0 & y=vscale(3) & width=600 & height=card_height|vscale & fill="$INFO[Window(10000).Property(script.plex.menu.focus)]" & border="$INFO[Window(10000).Property(script.plex.menu.accent_focus)]" %}
            {% endif %}
            <!-- one line, or the title over its server in font8 -->
            {% include "includes/menu_label.xml.tpl" with visible="String.IsEmpty(ListItem.Property(subtitle))" & x=20 & y=0 & width=432 & height=row_height|vscale & font="font20_title" & align="left" & color=text & scroll=45 & info="ListItem.Label" %}
            {% include "includes/menu_label.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(subtitle))" & x=20 & y=vscale(12) & width=432 & height=vscale(36) & font="font20_title" & align="left" & color=text & scroll=45 & info="ListItem.Label" %}
            {% include "includes/menu_label.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(subtitle))" & x=20 & y=vscale(48) & width=432 & height=vscale(22) & font="font8" & align="left" & color=subtitle & scroll=0 & info="ListItem.Property(subtitle)" %}
            <!-- Toggle slider (Manage Hubs: ListItem.Property(toggle) set) -->
            {% include "includes/menu_toggle.xml.tpl" with x=490 & y=toggle_y & focused=focused & prefix="!String.IsEmpty(ListItem.Property(buttons)) + String.IsEmpty(ListItem.Property(single)) + " %}
            <!-- Single-button toggle slider -->
            {% include "includes/menu_toggle.xml.tpl" with x=554 & y=toggle_y & focused=focused & prefix="!String.IsEmpty(ListItem.Property(single)) + " %}
            <!-- Pin icon (Libraries Picker: ListItem.Property(toggle) empty); a dimmed pin brightens in the focused pin column -->
            {% include "includes/menu_icon.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(buttons)) + String.IsEmpty(ListItem.Property(single)) + String.IsEmpty(ListItem.Property(toggle)) + String.IsEmpty(ListItem.Property(indicator.dim))" & x=495 & y=icon_y & size=26 & texture="$INFO[ListItem.Thumb]" & diffuse="FFFFFFFF" & tint="" %}
            {% if focused %}
            {% include "includes/menu_icon.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(buttons)) + String.IsEmpty(ListItem.Property(single)) + String.IsEmpty(ListItem.Property(toggle)) + !String.IsEmpty(ListItem.Property(indicator.dim)) + String.IsEqual(Window.Property(picker.column),pin) + String.IsEmpty(ListItem.Property(moving))" & x=495 & y=icon_y & size=26 & texture="$INFO[ListItem.Thumb]" & diffuse="99FFFFFF" & tint="" %}
            {% include "includes/menu_icon.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(buttons)) + String.IsEmpty(ListItem.Property(single)) + String.IsEmpty(ListItem.Property(toggle)) + !String.IsEmpty(ListItem.Property(indicator.dim)) + ![String.IsEqual(Window.Property(picker.column),pin) + String.IsEmpty(ListItem.Property(moving))]" & x=495 & y=icon_y & size=26 & texture="$INFO[ListItem.Thumb]" & diffuse="66FFFFFF" & tint="" %}
            {% else %}
            {% include "includes/menu_icon.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(buttons)) + String.IsEmpty(ListItem.Property(single)) + String.IsEmpty(ListItem.Property(toggle)) + !String.IsEmpty(ListItem.Property(indicator.dim))" & x=495 & y=icon_y & size=26 & texture="$INFO[ListItem.Thumb]" & diffuse="66FFFFFF" & tint="" %}
            {% endif %}
            {% include "includes/menu_icon.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(single)) + String.IsEmpty(ListItem.Property(toggle)) + String.IsEmpty(ListItem.Property(indicator.dim))" & x=559 & y=icon_y & size=26 & texture="$INFO[ListItem.Thumb]" & diffuse="FFFFFFFF" & tint="" %}
            {% if focused %}
            {% include "includes/menu_icon.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(single)) + String.IsEmpty(ListItem.Property(toggle)) + !String.IsEmpty(ListItem.Property(indicator.dim)) + String.IsEqual(Window.Property(picker.column),pin) + String.IsEmpty(ListItem.Property(moving))" & x=559 & y=icon_y & size=26 & texture="$INFO[ListItem.Thumb]" & diffuse="99FFFFFF" & tint="" %}
            {% include "includes/menu_icon.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(single)) + String.IsEmpty(ListItem.Property(toggle)) + !String.IsEmpty(ListItem.Property(indicator.dim)) + ![String.IsEqual(Window.Property(picker.column),pin) + String.IsEmpty(ListItem.Property(moving))]" & x=559 & y=icon_y & size=26 & texture="$INFO[ListItem.Thumb]" & diffuse="66FFFFFF" & tint="" %}
            <!-- Move arrows: bright in the focused move column or while moving -->
            {% include "includes/menu_icon.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(buttons)) + String.IsEmpty(ListItem.Property(single)) + String.IsEmpty(ListItem.Property(nomove)) + [String.IsEqual(Window.Property(picker.column),move) | !String.IsEmpty(ListItem.Property(moving))]" & x=559 & y=icon_y & size=26 & texture="script.plex/indicators/move.png" & diffuse="FFFFFFFF" & tint="" %}
            {% include "includes/menu_icon.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(buttons)) + String.IsEmpty(ListItem.Property(single)) + String.IsEmpty(ListItem.Property(nomove)) + ![String.IsEqual(Window.Property(picker.column),move) | !String.IsEmpty(ListItem.Property(moving))]" & x=559 & y=icon_y & size=26 & texture="script.plex/indicators/move.png" & diffuse="66FFFFFF" & tint="" %}
            {% else %}
            {% include "includes/menu_icon.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(single)) + String.IsEmpty(ListItem.Property(toggle)) + !String.IsEmpty(ListItem.Property(indicator.dim))" & x=559 & y=icon_y & size=26 & texture="$INFO[ListItem.Thumb]" & diffuse="66FFFFFF" & tint="" %}
            <!-- Move arrows -->
            {% include "includes/menu_icon.xml.tpl" with visible="!String.IsEmpty(ListItem.Property(buttons)) + String.IsEmpty(ListItem.Property(single)) + String.IsEmpty(ListItem.Property(nomove))" & x=559 & y=icon_y & size=26 & texture="script.plex/indicators/move.png" & diffuse="66FFFFFF" & tint="" %}
            {% endif %}
        </{{ layout }}>
        {% endfor %}
    </control>
    {% include "includes/menu_scrollbar.xml.tpl" with bar_id=bar_id & visible=shown & x=600 & area=50 & inset=4 & height=list_height|vscale & list_id=list_id %}
    {% endfor %}
{% endblock %}
