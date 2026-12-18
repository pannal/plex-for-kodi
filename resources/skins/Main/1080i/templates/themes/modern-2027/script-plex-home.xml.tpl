{% extends "default.xml.tpl" %}
{#- Home in the Modern (2027) theme: Plex Uno's look on PM4K's Home. The sidebar rail stands in for the header row (Home's own
    section list 101 and its server, user and Search buttons 201/202/203, in group 200, which Home's Back treats as
    the header); PM4K's tiles (includes/hub_*layout_*); and the hero, the focused hub item's title or logo, meta row
    and summary (HomeWindow.setHeroInfo()), over its art. PM4K moves its rows from Python, four slots it refills as you
    scroll; here they are PM4K's: one row per hub, scrolled by Kodi, the focused one placed below the hero by
    the rows' slides (Window.Property(hub.focus)). -#}
{% block headers %}<defaultcontrol>50</defaultcontrol>{% endblock %}
{% block background %}{% include "includes/default_background.xml.tpl" with home_panel=True %}{% endblock %}
{% block content %}
<!-- Place each row relative to the hero baseline. A clipping grouplist can't bound children
     translated by a skin animation: its software clip uses their unanimated origins. -->
<control type="group" id="50">
    <defaultcontrol>400</defaultcontrol>
    <posx>105</posx>
    {% if theme.compact_hubs %}
    <posy>{{ vscale(396) }}</posy>
    <animation effect="slide" end="0,{{ vscale(-80) }}" time="0" condition="!String.IsEmpty(Window.Property(hide.section_tabs))">Conditional</animation>
    {% else %}
    <posy>{{ vscale(486) }}</posy>
    {% endif %}
    <width>1920</width>
    <height>{{ vscale(1080) }}</height>
    <animation effect="slide" end="220,0" time="200" tween="sine" easing="inout" condition="ControlGroup(9000).HasFocus(0)">Conditional</animation>
    {% for i in range(core.hub_count) %}
    {% with group_id = i + 500 & hub_id = i + 400 %}
    <control type="group" id="{{ group_id }}">
        <visible>Integer.IsGreater(Container({{ hub_id }}).NumItems,0) + String.IsEmpty(Window.Property(drawing))</visible>
        {# Leave one pitch below the anchor for each preceding nonempty row still on screen.
           All translations are positive, including intermediate frames on a reversed move. #}
        {% for previous in range(i) %}
        <animation effect="slide" end="0,{{ vscale(471) }}" time="200" tween="sine" easing="inout" condition="!Integer.IsGreater(Window.Property(hub.focus),{{ previous }}) + Integer.IsGreater(Container({{ previous + 400 }}).NumItems,0)">Conditional</animation>
        {% endfor %}
        <!-- Keep earlier rows reachable by Up without drawing them behind the selected row. -->
        <animation effect="fade" start="100" end="0" time="200" tween="sine" easing="inout" condition="Integer.IsGreater(Window.Property(hub.focus),{{ i }})">Conditional</animation>
        <defaultcontrol>{{ hub_id }}</defaultcontrol>
        <width>1920</width>
        <height>{{ vscale(446) }}</height>
        <control type="label">
            <posx>10</posx>
            <posy>0</posy>
            <width>1000</width>
            <height>{{ vscale(87) }}</height>
            <font>font30_title</font>
            <align>left</align>
            <aligny>center</aligny>
            <textcolor>FFD2CCCE</textcolor>
            <shadowcolor>66000000</shadowcolor>
            <label>$INFO[Window.Property(hub.{{ hub_id }})]</label>
        </control>
        <control type="fixedlist" id="{{ hub_id }}">
            <posx>0</posx>
            <posy>{{ vscale(29) }}</posy>
            <width>1920</width>
            <height>{{ vscale(515) }}</height>
            {% if loop.is_first %}<onup condition="Control.IsVisible(320)">320</onup><onup>noop</onup>{% else %}<onup>{{ hub_id - 1 }}</onup>{% endif %}
            <ondown>{% if loop.is_last %}noop{% else %}{{ hub_id + 1 }}{% endif %}</ondown>
            <onleft condition="!String.IsEmpty(Window.Property(wrap.hubs))">noop</onleft>
            <onleft condition="String.IsEmpty(Window.Property(wrap.hubs))">101</onleft>
            <onright>noop</onright>
            <scrolltime>200</scrolltime>
            <orientation>horizontal</orientation>
            <focusposition>0</focusposition>
            <movement>5</movement>
            <preloaditems>4</preloaditems>
            {% include "includes/hub_itemlayout_poster.xml.tpl" %}
            {% include "includes/hub_itemlayout_square.xml.tpl" %}
            {% include "includes/hub_itemlayout_ar16x9.xml.tpl" %}
            {% include "includes/hub_focusedlayout_poster.xml.tpl" %}
            {% include "includes/hub_focusedlayout_square.xml.tpl" %}
            {% include "includes/hub_focusedlayout_ar16x9.xml.tpl" %}
        </control>
    </control>
    {% endwith %}
    {% endfor %}
</control>
<!-- A library whose rows came back with nothing in them (HomeWindow.showLibraryEmpty()): the library grid's message
     (library.xml.tpl's no_content block). -->
{% include "includes/centered_message.xml.tpl" with message_visible="!String.IsEmpty(Window.Property(library.empty))" & message_title=35132 & message_text=35133 %}
{% endblock content %}

{% block header %}
<!-- The hero (HomeWindow.HERO_GROUP_ID): the focused hub item's -->
<control type="group" id="9100">
    <!-- Same slide-with-the-sidebar-rail animation as group 50's hub content (see this file's
         own content block) - this overlay lives in the header block instead, as a sibling rather
         than a child of that group, so it needs its own copy of the animation to move in sync
         rather than inheriting it. -->
    <animation effect="slide" end="220,0" time="200" tween="sine" easing="inout" condition="ControlGroup(9000).HasFocus(0)">Conditional</animation>
    <!-- no_hero_art (LibraryWindow._setNoHeroArt, library.py): hide the whole overlay - not just
         the art box in default_background.xml.tpl - while nothing is bound yet (fresh entry before
         the hubs land, or a section with no hubs). No longer a per-item-type gate: the overlay
         shows for every focused hub item, whatever its type. -->
    <visible>!String.IsEmpty(Window.Property(title)) + String.IsEmpty(Window.Property(no_hero_art))</visible>
    <posx>52</posx>
    {# Only sections with tabs need the full header above their hero. #}
    {% if theme.compact_hubs %}
    <animation effect="slide" end="0,{{ vscale(-102) }}" time="0" condition="!String.IsEmpty(Window.Property(hide.section_tabs))">Conditional</animation>
    {% else %}
    <animation effect="slide" end="0,{{ vscale(-40) }}" time="0" condition="!String.IsEmpty(Window.Property(hide.section_tabs))">Conditional</animation>
    {% endif %}
    {# Center the 205-high Compact hero between the tab bar (125) and the hubs (396).
       Without tabs the same block is centered between the screen edge and the hubs (316).
       The full hero, 317 high with its summary, starts below the 125 tab header on library
       Recommended views (above the 486 hubs). Without tabs (Home root, pinned views, empty
       libraries) it slides up 40 to posy 85, centered between the screen edge and the hubs. #}
    <posy>{% if theme.compact_hubs %}{{ vscale(158) }}{% else %}{{ vscale(125) }}{% endif %}</posy>
    <height>{{ vscale(388) }}</height>
    {# A scrolling label keeps Kodi redrawing at 60 FPS while it scrolls, and some builds never stop it:
       each line scrolls only until the remote rests (theme.hero_scroll_rest seconds), then a still, cut-off copy
       takes over. #}
    {% for scrolling in (True, False) %}
    <control type="label">
        <visible>[String.IsEmpty(Window.Property(clear.logo)) + String.IsEmpty(Window.Property(hero.small_logo)) + !String.IsEqual(Window.Property(hero.type),playlist) + !String.IsEqual(Window.Property(hero.type),album) + !String.IsEqual(Window.Property(hero.type),artist)] + {% if scrolling %}!{% endif %}System.IdleTime({{ theme.hero_scroll_rest }})</visible>
        <posx>61</posx>
        <posy>0</posy>
        <width>1120</width>
        <height>{{ vscale(162) }}</height>
        <font>font45_title</font>
        <align>left</align>
        <aligny>center</aligny>
        <textcolor>FFFFFFFF</textcolor>
        <scroll>{% if scrolling %}true{% else %}false{% endif %}</scroll>
        <scrollspeed>35</scrollspeed>
        <label>$INFO[Window.Property(title)]</label>
    </control>
    {% endfor %}
    {% for scrolling in (True, False) %}
    <control type="label">
        <visible>[String.IsEqual(Window.Property(hero.type),artist)] + {% if scrolling %}!{% endif %}System.IdleTime({{ theme.hero_scroll_rest }})</visible>
        <posx>61</posx>
        <posy>{{ vscale(107) }}</posy>
        <width>1120</width>
        <height>{{ vscale(61) }}</height>
        <font>font45_title</font>
        <align>left</align>
        <aligny>top</aligny>
        <textcolor>FFFFFFFF</textcolor>
        <scroll>{% if scrolling %}true{% else %}false{% endif %}</scroll>
        <scrollspeed>35</scrollspeed>
        <label>$INFO[Window.Property(title)]</label>
    </control>
    {% endfor %}
    {% for hero_type in ('playlist', 'album') %}
    {% for scrolling in (True, False) %}
    <control type="label">
        <visible>[String.IsEqual(Window.Property(hero.type),{{ hero_type }})] + {% if scrolling %}!{% endif %}System.IdleTime({{ theme.hero_scroll_rest }})</visible>
        <posx>61</posx>
        <posy>{{ vscale(48) }}</posy>
        <width>1120</width>
        <height>{{ vscale(61) }}</height>
        <font>font45_title</font>
        <align>left</align>
        <aligny>bottom</aligny>
        <textcolor>FFFFFFFF</textcolor>
        <scroll>{% if scrolling %}true{% else %}false{% endif %}</scroll>
        <scrollspeed>35</scrollspeed>
        <label>$INFO[Window.Property(title)]</label>
    </control>
    {% endfor %}
    {% endfor %}
    <!-- No-clearlogo episode/season heading: the show's name in the playlist heading's slot, with
         hero.subtitle (episode title / season name) on the line below - the Episodes screen's own
         no-logo fallback (script-plex-episodes.xml.tpl), which shows both. -->
    {% for scrolling in (True, False) %}
    <control type="label">
        <visible>[String.IsEmpty(Window.Property(clear.logo)) + !String.IsEmpty(Window.Property(hero.small_logo))] + {% if scrolling %}!{% endif %}System.IdleTime({{ theme.hero_scroll_rest }})</visible>
        <posx>61</posx>
        <posy>{{ vscale(48) }}</posy>
        <width>1120</width>
        <height>{{ vscale(61) }}</height>
        <font>font45_title</font>
        <align>left</align>
        <aligny>bottom</aligny>
        <textcolor>FFFFFFFF</textcolor>
        <scroll>{% if scrolling %}true{% else %}false{% endif %}</scroll>
        <scrollspeed>35</scrollspeed>
        <label>$INFO[Window.Property(title)]</label>
    </control>
    {% endfor %}
    <control type="image">
        <visible>!String.IsEmpty(Window.Property(clear.logo)) + String.IsEmpty(Window.Property(hero.small_logo))</visible>
        <posx>61</posx>
        <posy>0</posy>
        <width>722</width>
        <height>{{ vscale(162) }}</height>
        <aspectratio align="left" aligny="bottom">keep</aspectratio>
        <texture background="true">$INFO[Window.Property(clear.logo)]</texture>
    </control>
    <!-- Two-line variant (hero.small_logo - episodes and rolled-up seasons, see setHeroInfo(),
         library.py): smaller box, leaves room for the hero.subtitle line underneath it - see this
         group's own CLEAR_LOGO_DIM_EPISODE comment (library.py) for the budget. -->
    <control type="image">
        <visible>!String.IsEmpty(Window.Property(clear.logo)) + !String.IsEmpty(Window.Property(hero.small_logo))</visible>
        <posx>61</posx>
        <posy>0</posy>
        <width>660</width>
        <height>{{ vscale(98) }}</height>
        <aspectratio align="left" aligny="bottom">keep</aspectratio>
        <texture background="true">$INFO[Window.Property(clear.logo)]</texture>
    </control>
    <!-- Second line under the show's clearlogo - the episode title, or the season name for a
         rolled-up season item (hero.subtitle, setHeroInfo() - library.py; a playlist's
         "<n> items &#8226; <runtime>" uses the font30_title copy below instead): 19px gap below the 98px logo (13px original
         gap + 6px explicit drop), font32_title (bold variant, 32px - see this session's font-size
         math for the box budget - ~1.3x box-to-font ratio matching font10/height=vscale(30)
         elsewhere in this row) sized to that box. -->
    {% for scrolling in (True, False) %}
    <control type="label">
        <!-- With or without the logo: the no-logo heading above sits over this same line. -->
        <visible>[!String.IsEmpty(Window.Property(hero.small_logo))] + {% if scrolling %}!{% endif %}System.IdleTime({{ theme.hero_scroll_rest }})</visible>
        <posx>61</posx>
        <posy>{{ vscale(117) }}</posy>
        <width>1120</width>
        <height>{{ vscale(51) }}</height>
        <font>font32_title</font>
        <align>left</align>
        <aligny>top</aligny>
        <textcolor>FFD2CCCE</textcolor>
        <scroll>{% if scrolling %}true{% else %}false{% endif %}</scroll>
        <scrollspeed>35</scrollspeed>
        <label>$INFO[Window.Property(hero.subtitle)]</label>
    </control>
    {% endfor %}
    <!-- Playlist/album copy of the line above: same slot and colour, font30_title instead of
         font32_title (on request) - a separate control only because a font can't be switched per
         item. -->
    {% for scrolling in (True, False) %}
    <control type="label">
        <visible>[String.IsEqual(Window.Property(hero.type),playlist) | String.IsEqual(Window.Property(hero.type),album)] + {% if scrolling %}!{% endif %}System.IdleTime({{ theme.hero_scroll_rest }})</visible>
        <posx>61</posx>
        <posy>{{ vscale(117) }}</posy>
        <width>1120</width>
        <height>{{ vscale(51) }}</height>
        <font>font30_title</font>
        <align>left</align>
        <aligny>top</aligny>
        <textcolor>FFD2CCCE</textcolor>
        <scroll>{% if scrolling %}true{% else %}false{% endif %}</scroll>
        <scrollspeed>35</scrollspeed>
        <label>$INFO[Window.Property(hero.subtitle)]</label>
    </control>
    {% endfor %}
    {% include "includes/pp_meta_row.xml.tpl" %}
    {% if not theme.compact_hubs %}
    <control type="textbox">
        <posx>61</posx>
        <posy>{{ vscale(227) }}</posy>
        <width>813</width>
        <height>{{ vscale(90) }}</height>
        <font>font10</font>
        <align>left</align>
        <textcolor>FFD2CCCE</textcolor>
        <shadowcolor>66000000</shadowcolor>
        <!-- No autoscroll: setHeroInfo() cuts the summary to these three lines (HERO_SUMMARY_CHARS), and a scrolling
             text would redraw the screen every frame for as long as Home sits still on the item. -->
        <label>$INFO[Window.Property(summary)]</label>
    </control>
    {% endif %}
</control>
{% include "includes/home_loading.xml.tpl" %}
<control type="group">
    <posx>0</posx>
    <posy>0</posy>
    <width>1920</width>
    <height>{{ vscale(125) }}</height>

    {% include "includes/adaptive_clock_and_wordmark.xml.tpl" %}
    {# The collapsed audio widget (includes/header_audio_widget.xml.tpl). Its onleft prefers the section-tabs row
       (320) when it's on screen - the symmetric return path for that row's own onright into this widget -
       falling back to the sidebar rail (101) when there's no tab row (a 'mixed' section) to land on. #}
    {% include "includes/header_audio_widget.xml.tpl" with audio_onleft=101 %}
</control>
<!-- The rail, in group 200: Home's Back and Context menu move focus to 200, PM4K's header -->
<control type="group" id="200">
    <posx>0</posx>
    <posy>0</posy>
    <width>1920</width>
    <height>1080</height>
    <defaultcontrol>101</defaultcontrol>
    {% include "includes/sidebar.xml.tpl" with sidebar_list_id=101 & sidebar_user_id=202 & sidebar_server_id=201 & sidebar_search_id=203 %}
</control>
<!-- The server list (show.servers) and the user menu (show.options), PM4K's, beside the rail -->
<control type="group">
    <visible>Control.HasFocus(260) | !String.IsEmpty(Window.Property(show.servers))</visible>
    <posx>320</posx>
    <posy>{{ vscale(60) }}</posy>
    <control type="image" id="800">
        <posx>-40</posx>
        <posy>{{ vscale(-40) }}</posy>
        <width>580</width>
        <height>{{ vscale(146) }}</height>
        <texture border="42">script.plex/drop-shadow.png</texture>
    </control>
    {% include "includes/home_user_list.xml.tpl" with list_onleft=201 & list_onright=261 & scrollbar_onleft=260 %}

</control>
<control type="group" id="901">
    <visible>Control.HasFocus(250) | !String.IsEmpty(Window.Property(show.options))</visible>
    <posx>320</posx>
    <posy>{{ vscale(42) }}</posy>
    <control type="image" id="801">
        <posx>-40</posx>
        <posy>{{ vscale(-40) }}</posy>
        <width>380</width>
        <height>{{ vscale(146) }}</height>
        <texture border="42">script.plex/drop-shadow.png</texture>
    </control>
    {% include "includes/home_options_list.xml.tpl" with list_onleft=202 %}
</control>
{# A library section's tabs over its rows (HomeWindow.showSectionTabs()): Recommended, these rows, then its grid's
   own. Down to the rows; the first row's up comes back here. #}
{% with tab_ondown = 50 %}{% include "includes/section_tabs.xml.tpl" %}{% endwith %}
{% endblock header %}