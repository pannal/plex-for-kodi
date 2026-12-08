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
<control type="group">
    <visible>!String.IsEmpty(Window.Property(library.empty))</visible>
    <posx>0</posx>
    <posy>{{ vscale(465) }}</posy>
    <control type="label">
        <scroll>false</scroll>
        <posx>60</posx>
        <posy>0</posy>
        <width>1800</width>
        <height>{{ vscale(35) }}</height>
        <font>font13</font>
        <align>center</align>
        <textcolor>FFFFFFFF</textcolor>
        <label>[B]$ADDON[{{ core.addon_id }} 35132][/B]</label>
    </control>
    <control type="label">
        <scroll>false</scroll>
        <posx>60</posx>
        <posy>{{ vscale(60) }}</posy>
        <width>1800</width>
        <height>{{ vscale(35) }}</height>
        <font>font13</font>
        <align>center</align>
        <textcolor>FFCCCCCC</textcolor>
        <label>$ADDON[{{ core.addon_id }} 35133]</label>
    </control>
</control>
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
    {% endif %}
    {# Center the 205-high Compact hero between the tab bar (125) and the hubs (396).
       Without tabs the same block is centered between the screen edge and the hubs (316). #}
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

    {# A solid background can have any colour. The empty or hidden hero uses the dark panel. #}
    {% with art_visible = "String.IsEmpty(Window.Property(use_solid_background)) + !String.IsEmpty(Window.Property(dynamic_backgrounds)) + !String.IsEmpty(Window.Property(background)) + String.IsEmpty(Window.Property(hero.no_art)) + String.IsEmpty(Window.Property(no_hero_art))" %}
    <control type="image">
        <visible>{{ art_visible }} + !String.IsEmpty(Window.Property(header.tint))</visible>
        <right>0</right><top>0</top><width>520</width><height>{{ vscale(190) }}</height>
        {# Hold the outgoing texture until the bright frame has begun to recede. #}
        <animation effect="fade" start="100" end="0" delay="100" time="175">Hidden</animation>
        <animation effect="fade" start="0" end="100" time="120">Visible</animation>
        <fadetime>250</fadetime>
        <texture>script.plex/modern-2027/masks/header-tints/t$INFO[Window.Property(header.tint.texture)].png</texture>
    </control>
    {% for dx, dy, ink in ((-1, 0, 'edge'), (1, 0, 'edge'), (0, -1, 'edge'), (0, 1, 'edge'), (0, 0, 'black'), (0, 0, 'white')) %}
    <control type="label"{% if ink == 'black' %} id="9221"{% elif ink == 'edge' and dx == -1 %} id="9222"{% endif %}>
        {% if ink == 'edge' %}
        <visible>!String.IsEmpty(Window.Property(use_solid_background)) + String.IsEmpty(Window.Property(clock.solid_ink))</visible>
        {% elif ink == 'black' %}
        <visible>[{{ art_visible }} + String.IsEqual(Window.Property(clock.ink),black)] | String.IsEqual(Window.Property(clock.solid_ink),black)</visible>
        {% else %}
        <visible>![{{ art_visible }} + String.IsEqual(Window.Property(clock.ink),black)] + !String.IsEqual(Window.Property(clock.solid_ink),black)</visible>
        {% endif %}
        {% if ink != 'edge' %}<animation effect="fade" start="0" end="100" time="140" reversible="true">VisibleChange</animation>{% endif %}
        {% include "includes/clock_fields.xml.tpl" %}
        <textcolor>{% if ink == 'white' %}FFFFFFFF{% else %}FF000000{% endif %}</textcolor>
    </control>
    {% endfor %}
    {% for provider in ('plex', 'jellyfin', 'silo') %}
    <control type="image">
        <visible>[[{{ art_visible }} + String.IsEqual(Window.Property(wordmark.ink),black)] | String.IsEqual(Window.Property(clock.solid_ink),black)] + String.IsEqual(Window(10000).Property(script.plex.server_type),{{ provider }})</visible>
        <animation effect="fade" start="0" end="100" time="140" reversible="true">VisibleChange</animation>
        <posx>153r</posx><posy>{{ vscale(42) }}</posy>
        <width>93</width><height>{{ vscale(43) }}</height>
        <aspectratio scalediffuse="true">keep</aspectratio>
        <texture diffuse="script.plex/modern-2027/masks/{{ provider }}-wordmark.png">script.plex/home/$INFO[Window(10000).Property(script.plex.server_type)].png</texture>
    </control>
    {% endfor %}
    {% for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (0, 0)) %}
    <control type="image">
        {% if dx or dy %}
        <visible>Control.IsVisible(9222)</visible>
        <colordiffuse>FF000000</colordiffuse>
        {% else %}
        <animation effect="fade" start="0" end="100" time="140" reversible="true">VisibleChange</animation>
        <visible>![[{{ art_visible }} + String.IsEqual(Window.Property(wordmark.ink),black)] | String.IsEqual(Window.Property(clock.solid_ink),black)]</visible>
        {% endif %}
        <posx>{{ 153 - dx }}r</posx><posy>{{ vscale(42) + dy }}</posy>
        <width>93</width><height>{{ vscale(43) }}</height>
        <aspectratio>keep</aspectratio>
        <texture>script.plex/home/$INFO[Window(10000).Property(script.plex.server_type)].png</texture>
    </control>
    {% endfor %}
    {% endwith %}
    <control type="group">
        <visible>Player.HasAudio + String.IsEmpty(Window(10000).Property(script.plex.theme_playing))</visible>
        {# 360r matches default.xml.tpl's own header widget - same collapsed-thumbnail/popout design,
           see that file's copy of this group for the full layout reasoning. onleft prefers the
           section-tabs row (320, includes/section_tabs.xml.tpl) when it's actually on screen - the
           symmetric return path for that row's own onright into this widget - falling back to the
           sidebar rail (9001), same as library.xml.tpl's own copy of this group, when there's no
           tab row (a 'mixed' section) to land on. #}
        <posx>360r</posx>
        <posy>0</posy>
        {# Collapsed to just the art thumbnail: 63x63, rounded through square-mask.png with the mask pinned
           to the control's own bounds - the corner treatment the music library's track rows use
           (includes/track_row.xml.tpl), at a smaller size. Centred in the 135px header (36 above and
           below). No zoom on focus - the ring below is the whole focus treatment. #}
        <control type="group">
            <control type="button" id="204">
                <posx>0</posx>
                <posy>{{ vscale(31) }}</posy>
                <width>63</width>
                <height>{{ vscale(63) }}</height>
                <onleft condition="Control.IsVisible(320)">320</onleft>
                <onleft>101</onleft>
                <ondown>50</ondown>
                <texturefocus>-</texturefocus>
                <texturenofocus>-</texturenofocus>
                <label> </label>
            </control>
            <control type="image">
                <posx>0</posx>
                <posy>{{ vscale(31) }}</posy>
                <width>63</width>
                <height>{{ vscale(63) }}</height>
                <texture diffuse="script.plex/masks/square-mask.png">$INFO[Player.Art(thumb)]</texture>
                <aspectratio scalediffuse="false">scale</aspectratio>
            </control>
            {# Focus ring: the music grid's recipe (script-plex-squares.xml.tpl) - a flat white square diffused
               through an RGBA ring mask, tinted FFE9A20D, in a box 6px larger than the art at -3 on both axes.
               Its own mask rather than the shared ring-mask-square.png, though: that one is a 3px ring at its
               488px authored size, which scales to ~0.4px in a 69px box and all but disappears. This mask is
               authored at 69px native with a 2px ring, its corner radius square-mask.png's own (~2px at 63px)
               plus the 3px offset. selected.png's 9-slice border was rejected here long ago for the mirror-image
               reason - its stroke width is baked into the source pixels and can't be scaled down. #}
            <control type="image">
                <visible>Control.HasFocus(204)</visible>
                <posx>-3</posx>
                <posy>{{ vscale(28) }}</posy>
                <width>69</width>
                <height>{{ vscale(69) }}</height>
                <texture>script.plex/masks/ring-mask-square-69.png</texture>
                <colordiffuse>FFE9A20D</colordiffuse>
            </control>
        </control>

        <control type="group">
            <visible>Control.HasFocus(204)</visible>
            <animation effect="fade" start="0" end="100" time="120" reversible="true">Visible</animation>
            {# Extends over the time label by design - this group is declared after it, so it draws on top rather
               than shifting it. Card is 75 tall around the 63px art (6px beyond it top and bottom), starting
               12px past the art's right edge; text/progress sit 15px inside it. Title over artist, both font8,
               in the track rows' colours (includes/track_row.xml.tpl): white title, AAFFFFFF artist. #}
            <control type="image">
                <posx>75</posx>
                <posy>{{ vscale(25) }}</posy>
                <width>260</width>
                <height>{{ vscale(75) }}</height>
                <texture colordiffuse="E0000000" border="10">script.plex/white-square-rounded.png</texture>
            </control>
            <control type="label">
                <posx>90</posx>
                <posy>{{ vscale(35) }}</posy>
                <width>230</width>
                <height>{{ vscale(20) }}</height>
                <font>font8</font>
                <align>left</align>
                <aligny>center</aligny>
                <textcolor>FFFFFFFF</textcolor>
                <info>MusicPlayer.Title</info>
            </control>
            <control type="label">
                <posx>90</posx>
                <posy>{{ vscale(59) }}</posy>
                <width>230</width>
                <height>{{ vscale(20) }}</height>
                <font>font8</font>
                <align>left</align>
                <aligny>center</aligny>
                <textcolor>AAFFFFFF</textcolor>
                <info>MusicPlayer.Artist</info>
            </control>
            <control type="progress">
                <description>Progressbar</description>
                <posx>90</posx>
                <posy>{{ vscale(89) }}</posy>
                <width>230</width>
                <height>{{ vscale(1) }}</height>
                <texturebg colordiffuse="9AFFFFFF">script.plex/white-square-1px.png</texturebg>
                <lefttexture>-</lefttexture>
                <midtexture colordiffuse="FFCC7B19">script.plex/white-square-1px.png</midtexture>
                <righttexture>-</righttexture>
                <overlaytexture>-</overlaytexture>
                <info>Player.Progress</info>
            </control>
        </control>
    </control>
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
    <control type="list" id="260">
        <hitrect x="0" y="-10" w="500" h="910" />
        <posx>0</posx>
        <posy>0</posy>
        <width>500</width>
        <height>{{ vscale(900) }}</height>
        <onleft>201</onleft>
        <onright>261</onright>
        <onunfocus>SetProperty(show.servers,)</onunfocus>
        <scrolltime>200</scrolltime>
        <orientation>vertical</orientation>
        <pagecontrol>261</pagecontrol>
        <!-- ITEM LAYOUT ########################################## -->
        <itemlayout height="{{ vscale(100) }}">
            <control type="image">
                <visible>!String.IsEmpty(ListItem.Property(first))</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>500</width>
                <height>{{ vscale(100) }}</height>
                <texture colordiffuse="FF1F1F1F" border="10">script.plex/white-square-top-rounded.png</texture>
            </control>
            <control type="image">
                <visible>String.IsEmpty(ListItem.Property(first)) + String.IsEmpty(ListItem.Property(last)) + String.IsEmpty(ListItem.Property(only))</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>500</width>
                <height>{{ vscale(100) }}</height>
                <texture colordiffuse="FF1F1F1F">script.plex/white-square.png</texture>
            </control>
            <control type="image">
                <visible>!String.IsEmpty(ListItem.Property(last))</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>500</width>
                <height>{{ vscale(100) }}</height>
                <texture flipy="true" colordiffuse="FF1F1F1F" border="10">script.plex/white-square-top-rounded.png</texture>
            </control>
            <control type="image">
                <visible>!String.IsEmpty(ListItem.Property(only))</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>500</width>
                <height>{{ vscale(100) }}</height>
                <texture colordiffuse="FF1F1F1F" border="10">script.plex/white-square-top-rounded.png</texture>
            </control>
            <control type="group">
                <visible>!String.IsEmpty(ListItem.Label2)</visible>
                <control type="label">
                    <posx>20</posx>
                    <posy>{{ vscale(20) }}</posy>
                    <width>400</width>
                    <height>{{ vscale(35) }}</height>
                    <font>font12</font>
                    <align>left</align>
                    <aligny>center</aligny>
                    <textcolor>FFFFFFFF</textcolor>
                    <label>$INFO[ListItem.Label]</label>
                </control>
                <control type="label">
                    <posx>20</posx>
                    <posy>{{ vscale(50) }}</posy>
                    <width>400</width>
                    <height>{{ vscale(35) }}</height>
                    <font>font12</font>
                    <align>left</align>
                    <aligny>center</aligny>
                    <textcolor>FFA0A0A0</textcolor>
                    <label>$INFO[ListItem.Label2]</label>
                </control>
            </control>
            <control type="label">
                <visible>String.IsEmpty(ListItem.Label2)</visible>
                <posx>20</posx>
                <posy>0</posy>
                <width>400</width>
                <height>{{ vscale(100) }}</height>
                <font>font12</font>
                <align>left</align>
                <aligny>center</aligny>
                <textcolor>FFFFFFFF</textcolor>
                <label>$INFO[ListItem.Label]</label>
            </control>

            <!-- not status + not current + local -->
            <control type="image">
                <visible>String.IsEmpty(ListItem.Property(status)) + String.IsEmpty(ListItem.Property(current)) + !String.IsEmpty(ListItem.Property(local)) </visible>
                <posx>456</posx>
                <posy>{{ vscale(38) }}</posy>
                <width>24</width>
                <height>{{ vscale(21) }}</height>
                <texture>script.plex/home/device/home.png</texture>
            </control>
            <!-- not status + current + local -->
            <control type="image">
                <visible>String.IsEmpty(ListItem.Property(status)) + !String.IsEmpty(ListItem.Property(current)) + !String.IsEmpty(ListItem.Property(local)) </visible>
                <posx>415</posx>
                <posy>{{ vscale(38) }}</posy>
                <width>24</width>
                <height>{{ vscale(21) }}</height>
                <texture>script.plex/home/device/home.png</texture>
            </control>
            <!-- status + not current + local -->
            <control type="image">
                <visible>!String.IsEmpty(ListItem.Property(status)) + String.IsEmpty(ListItem.Property(current)) + !String.IsEmpty(ListItem.Property(local)) </visible>
                <posx>415</posx>
                <posy>{{ vscale(38) }}</posy>
                <width>24</width>
                <height>{{ vscale(21) }}</height>
                <texture>script.plex/home/device/home.png</texture>
            </control>
            <!-- status + current + local -->
            <control type="image">
                <visible>!String.IsEmpty(ListItem.Property(status)) + !String.IsEmpty(ListItem.Property(current)) + !String.IsEmpty(ListItem.Property(local)) </visible>
                <posx>374</posx>
                <posy>{{ vscale(38) }}</posy>
                <width>24</width>
                <height>{{ vscale(21) }}</height>
                <texture>script.plex/home/device/home.png</texture>
            </control>
            <!-- status + not current -->
            <control type="image">
                <visible>!String.IsEmpty(ListItem.Property(status)) + String.IsEmpty(ListItem.Property(current))</visible>
                <posx>456</posx>
                <posy>{{ vscale(38) }}</posy>
                <width>24</width>
                <height>{{ vscale(24) }}</height>
                <texture>script.plex/home/device/$INFO[ListItem.Property(status)]</texture>
            </control>
            <!-- status + current -->
            <control type="image">
                <visible>!String.IsEmpty(ListItem.Property(status)) + !String.IsEmpty(ListItem.Property(current))</visible>
                <posx>415</posx>
                <posy>{{ vscale(38) }}</posy>
                <width>24</width>
                <height>{{ vscale(24) }}</height>
                <texture>script.plex/home/device/$INFO[ListItem.Property(status)]</texture>
            </control>
            <control type="image">
                <visible>!String.IsEmpty(ListItem.Property(current))</visible>
                <posx>449</posx>
                <posy>{{ vscale(38) }}</posy>
                <width>31</width>
                <height>{{ vscale(24) }}</height>
                <texture colordiffuse="FFFFFFFF">script.plex/home/device/check.png</texture>
            </control>

        </itemlayout>
        <focusedlayout height="{{ vscale(100) }}">
            <control type="image">
                <visible>!String.IsEmpty(ListItem.Property(first))</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>500</width>
                <height>{{ vscale(100) }}</height>
                <texture colordiffuse="FFE5A00D" border="10">script.plex/white-square-top-rounded.png</texture>
            </control>
            <control type="image">
                <visible>String.IsEmpty(ListItem.Property(first)) + String.IsEmpty(ListItem.Property(last)) + String.IsEmpty(ListItem.Property(only))</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>500</width>
                <height>{{ vscale(100) }}</height>
                <texture colordiffuse="FFE5A00D">script.plex/white-square.png</texture>
            </control>
            <control type="image">
                <visible>!String.IsEmpty(ListItem.Property(last))</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>500</width>
                <height>{{ vscale(100) }}</height>
                <texture flipy="true" colordiffuse="FFE5A00D" border="10">script.plex/white-square-top-rounded.png</texture>
            </control>
            <control type="image">
                <visible>!String.IsEmpty(ListItem.Property(only))</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>500</width>
                <height>{{ vscale(100) }}</height>
                <texture colordiffuse="FFE5A00D" border="10">script.plex/white-square-top-rounded.png</texture>
            </control>
            <control type="group">
                <visible>!String.IsEmpty(ListItem.Label2)</visible>
                <control type="label">
                    <posx>20</posx>
                    <posy>{{ vscale(20) }}</posy>
                    <width>400</width>
                    <height>{{ vscale(35) }}</height>
                    <font>font12</font>
                    <align>left</align>
                    <aligny>center</aligny>
                    <textcolor>FF000000</textcolor>
                    <label>$INFO[ListItem.Label]</label>
                </control>
                <control type="label">
                    <posx>20</posx>
                    <posy>{{ vscale(50) }}</posy>
                    <width>400</width>
                    <height>{{ vscale(35) }}</height>
                    <font>font12</font>
                    <align>left</align>
                    <aligny>center</aligny>
                    <textcolor>FFFFFFFF</textcolor>
                    <label>$INFO[ListItem.Label2]</label>
                </control>
            </control>
            <control type="label">
                <visible>String.IsEmpty(ListItem.Label2)</visible>
                <posx>20</posx>
                <posy>0</posy>
                <width>400</width>
                <height>{{ vscale(100) }}</height>
                <font>font12</font>
                <align>left</align>
                <aligny>center</aligny>
                <textcolor>FF000000</textcolor>
                <label>$INFO[ListItem.Label]</label>
            </control>

            <!-- not status + not current + local -->
            <control type="image">
                <visible>String.IsEmpty(ListItem.Property(status)) + String.IsEmpty(ListItem.Property(current)) + !String.IsEmpty(ListItem.Property(local)) </visible>
                <posx>456</posx>
                <posy>{{ vscale(38) }}</posy>
                <width>24</width>
                <height>{{ vscale(21) }}</height>
                <texture>script.plex/home/device/home.png</texture>
            </control>
            <!-- not status + current + local -->
            <control type="image">
                <visible>String.IsEmpty(ListItem.Property(status)) + !String.IsEmpty(ListItem.Property(current)) + !String.IsEmpty(ListItem.Property(local)) </visible>
                <posx>415</posx>
                <posy>{{ vscale(38) }}</posy>
                <width>24</width>
                <height>{{ vscale(21) }}</height>
                <texture>script.plex/home/device/home.png</texture>
            </control>
            <!-- status + not current + local -->
            <control type="image">
                <visible>!String.IsEmpty(ListItem.Property(status)) + String.IsEmpty(ListItem.Property(current)) + !String.IsEmpty(ListItem.Property(local)) </visible>
                <posx>415</posx>
                <posy>{{ vscale(38) }}</posy>
                <width>24</width>
                <height>{{ vscale(21) }}</height>
                <texture>script.plex/home/device/home.png</texture>
            </control>
            <!-- status + current + local -->
            <control type="image">
                <visible>!String.IsEmpty(ListItem.Property(status)) + !String.IsEmpty(ListItem.Property(current)) + !String.IsEmpty(ListItem.Property(local)) </visible>
                <posx>374</posx>
                <posy>{{ vscale(38) }}</posy>
                <width>24</width>
                <height>{{ vscale(21) }}</height>
                <texture>script.plex/home/device/home.png</texture>
            </control>
            <control type="image">
                <visible>!String.IsEmpty(ListItem.Property(status)) + String.IsEmpty(ListItem.Property(current))</visible>
                <posx>456</posx>
                <posy>{{ vscale(38) }}</posy>
                <width>24</width>
                <height>{{ vscale(24) }}</height>
                <texture>script.plex/home/device/focus-$INFO[ListItem.Property(status)]</texture>
            </control>
            <control type="image">
                <visible>!String.IsEmpty(ListItem.Property(status)) + !String.IsEmpty(ListItem.Property(current))</visible>
                <posx>415</posx>
                <posy>{{ vscale(38) }}</posy>
                <width>24</width>
                <height>{{ vscale(24) }}</height>
                <texture>script.plex/home/device/focus-$INFO[ListItem.Property(status)]</texture>
            </control>
            <control type="image">
                <visible>!String.IsEmpty(ListItem.Property(current))</visible>
                <posx>449</posx>
                <posy>{{ vscale(38) }}</posy>
                <width>31</width>
                <height>{{ vscale(24) }}</height>
                <texture colordiffuse="FF000000">script.plex/home/device/check.png</texture>
            </control>

        </focusedlayout>
    </control>

    <control type="scrollbar" id="261">
        <posx>492</posx>
        <posy>{{ vscale(20) }}</posy>
        <width>8</width>
        <height>{{ vscale(860) }}</height>
        <texturesliderbackground>-</texturesliderbackground>
        <texturesliderbar colordiffuse="20FFFFFF" border="4">script.plex/white-square.png</texturesliderbar>
        <texturesliderbarfocus colordiffuse="20E5A00D" border="4">script.plex/white-square.png</texturesliderbarfocus>
        <textureslidernib>-</textureslidernib>
        <textureslidernibfocus>-</textureslidernibfocus>
        <pulseonselect>false</pulseonselect>
        <orientation>vertical</orientation>
        <showonepage>false</showonepage>
        <onleft>260</onleft>
    </control>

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
    <control type="list" id="250">
        <hitrect x="0" y="-10" w="300" h="422" />
        <posx>0</posx>
        <posy>0</posy>
        <width>300</width>
        <height>{{ vscale(422) }}</height>
        <onleft>202</onleft>
        <onunfocus>SetProperty(show.options,)</onunfocus>
        <scrolltime>200</scrolltime>
        <orientation>vertical</orientation>
        <!-- ITEM LAYOUT ########################################## -->
        <itemlayout height="{{ vscale(66) }}">
            <control type="image">
                <visible>!String.IsEmpty(ListItem.Property(first))</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>300</width>
                <height>{{ vscale(66) }}</height>
                <texture colordiffuse="FF1F1F1F" border="10">script.plex/white-square-top-rounded.png</texture>
            </control>
            <control type="image">
                <visible>String.IsEmpty(ListItem.Property(first)) + String.IsEmpty(ListItem.Property(last)) + String.IsEmpty(ListItem.Property(only))</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>300</width>
                <height>{{ vscale(66) }}</height>
                <texture colordiffuse="FF1F1F1F">script.plex/white-square.png</texture>
            </control>
            <control type="image">
                <visible>!String.IsEmpty(ListItem.Property(last))</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>300</width>
                <height>{{ vscale(66) }}</height>
                <texture flipy="true" colordiffuse="FF1F1F1F" border="10">script.plex/white-square-top-rounded.png</texture>
            </control>
            <control type="image">
                <visible>!String.IsEmpty(ListItem.Property(only))</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>300</width>
                <height>{{ vscale(66) }}</height>
                <texture colordiffuse="FF1F1F1F" border="10">script.plex/white-square-rounded.png</texture>
            </control>
            <control type="label">
                <posx>0</posx>
                <posy>0</posy>
                <width>300</width>
                <height>{{ vscale(66) }}</height>
                <font>font12</font>
                <align>center</align>
                <aligny>center</aligny>
                <textcolor>FFFFFFFF</textcolor>
                <label>$INFO[ListItem.Label]</label>
            </control>
        </itemlayout>
        <focusedlayout height="{{ vscale(66) }}">
            <control type="image">
                <visible>!String.IsEmpty(ListItem.Property(first))</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>300</width>
                <height>{{ vscale(66) }}</height>
                <texture colordiffuse="FFE5A00D" border="10">script.plex/white-square-top-rounded.png</texture>
            </control>
            <control type="image">
                <visible>String.IsEmpty(ListItem.Property(first)) + String.IsEmpty(ListItem.Property(last)) + String.IsEmpty(ListItem.Property(only))</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>300</width>
                <height>{{ vscale(66) }}</height>
                <texture colordiffuse="FFE5A00D">script.plex/white-square.png</texture>
            </control>
            <control type="image">
                <visible>!String.IsEmpty(ListItem.Property(last))</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>300</width>
                <height>{{ vscale(66) }}</height>
                <texture flipy="true" colordiffuse="FFE5A00D" border="10">script.plex/white-square-top-rounded.png</texture>
            </control>
            <control type="image">
                <visible>!String.IsEmpty(ListItem.Property(only))</visible>
                <posx>0</posx>
                <posy>0</posy>
                <width>300</width>
                <height>{{ vscale(66) }}</height>
                <texture colordiffuse="FFE5A00D" border="10">script.plex/white-square-rounded.png</texture>
            </control>
            <control type="label">
                <posx>0</posx>
                <posy>0</posy>
                <width>300</width>
                <height>{{ vscale(66) }}</height>
                <font>font12</font>
                <align>center</align>
                <aligny>center</aligny>
                <textcolor>FF000000</textcolor>
                <label>$INFO[ListItem.Label]</label>
            </control>
        </focusedlayout>
    </control>
</control>
{# A library section's tabs over its rows (HomeWindow.showSectionTabs()): Recommended, these rows, then its grid's
   own. Down to the rows; the first row's up comes back here. #}
{% with tab_ondown = 50 %}{% include "includes/section_tabs.xml.tpl" %}{% endwith %}
{% endblock header %}
