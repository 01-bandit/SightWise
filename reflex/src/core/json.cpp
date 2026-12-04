// =============================================================================
// json.cpp - implementation of the minimal JSON parser (see json.h)
//
// The parser walks the text with an index `pos_`. Every parse_* function either
// consumes its token and returns true, or sets an error message and returns false.
// =============================================================================
#include "json.h"

#include <cstdio>
#include <cstdlib>

namespace sw {
namespace json {

const Value* Value::get(const std::string& key) const {
    if (type != Type::Object) return nullptr;
    for (const auto& kv : obj)
        if (kv.first == key) return &kv.second;
    return nullptr;
}

namespace {

constexpr int kMaxDepth = 32;

class Parser {
public:
    explicit Parser(const std::string& t) : text_(t) {}

    bool parse_document(Value& out) {
        skip_ws();
        if (!parse_value(out, 0)) return false;
        skip_ws();
        if (pos_ != text_.size()) return fail("trailing characters after JSON value");
        return true;
    }

    std::string error;

private:
    const std::string& text_;
    std::size_t pos_ = 0;

    bool fail(const char* msg) {
        char buf[128];
        std::snprintf(buf, sizeof buf, "%s at offset %zu", msg, pos_);
        error = buf;
        return false;
    }

    bool at_end() const { return pos_ >= text_.size(); }
    char peek() const { return at_end() ? '\0' : text_[pos_]; }

    void skip_ws() {
        while (!at_end() && (text_[pos_] == ' ' || text_[pos_] == '\t' ||
                             text_[pos_] == '\n' || text_[pos_] == '\r'))
            ++pos_;
    }

    bool match_word(const char* w) {
        std::size_t i = 0;
        while (w[i]) {
            if (pos_ + i >= text_.size() || text_[pos_ + i] != w[i]) return false;
            ++i;
        }
        pos_ += i;
        return true;
    }

    bool parse_value(Value& v, int depth) {
        if (depth > kMaxDepth) return fail("nesting too deep");
        skip_ws();
        char c = peek();
        if (c == '{') return parse_object(v, depth);
        if (c == '[') return parse_array(v, depth);
        if (c == '"') {
            v.type = Value::Type::String;
            return parse_string(v.str);
        }
        if (c == '-' || (c >= '0' && c <= '9')) return parse_number(v);
        if (match_word("true")) { v.type = Value::Type::Bool; v.b = true; return true; }
        if (match_word("false")) { v.type = Value::Type::Bool; v.b = false; return true; }
        if (match_word("null")) { v.type = Value::Type::Null; return true; }
        return fail("unexpected character");
    }

    bool parse_object(Value& v, int depth) {
        v.type = Value::Type::Object;
        ++pos_;  // '{'
        skip_ws();
        if (peek() == '}') { ++pos_; return true; }
        while (true) {
            skip_ws();
            if (peek() != '"') return fail("expected string key");
            std::string key;
            if (!parse_string(key)) return false;
            skip_ws();
            if (peek() != ':') return fail("expected ':'");
            ++pos_;
            Value member;
            if (!parse_value(member, depth + 1)) return false;
            v.obj.emplace_back(std::move(key), std::move(member));
            skip_ws();
            if (peek() == ',') { ++pos_; continue; }
            if (peek() == '}') { ++pos_; return true; }
            return fail("expected ',' or '}'");
        }
    }

    bool parse_array(Value& v, int depth) {
        v.type = Value::Type::Array;
        ++pos_;  // '['
        skip_ws();
        if (peek() == ']') { ++pos_; return true; }
        while (true) {
            Value item;
            if (!parse_value(item, depth + 1)) return false;
            v.arr.push_back(std::move(item));
            skip_ws();
            if (peek() == ',') { ++pos_; continue; }
            if (peek() == ']') { ++pos_; return true; }
            return fail("expected ',' or ']'");
        }
    }

    // JSON number grammar: -? (0 | [1-9][0-9]*) (. [0-9]+)? ([eE] [+-]? [0-9]+)?
    // We check the grammar by hand, then let strtod do the conversion.
    bool parse_number(Value& v) {
        std::size_t start = pos_;
        if (peek() == '-') ++pos_;
        if (peek() == '0') {
            ++pos_;
        } else if (peek() >= '1' && peek() <= '9') {
            while (peek() >= '0' && peek() <= '9') ++pos_;
        } else {
            return fail("bad number");
        }
        if (peek() == '.') {
            ++pos_;
            if (!(peek() >= '0' && peek() <= '9')) return fail("bad fraction");
            while (peek() >= '0' && peek() <= '9') ++pos_;
        }
        if (peek() == 'e' || peek() == 'E') {
            ++pos_;
            if (peek() == '+' || peek() == '-') ++pos_;
            if (!(peek() >= '0' && peek() <= '9')) return fail("bad exponent");
            while (peek() >= '0' && peek() <= '9') ++pos_;
        }
        std::string token = text_.substr(start, pos_ - start);
        v.type = Value::Type::Number;
        v.num = std::strtod(token.c_str(), nullptr);
        return true;
    }

    static int hex_val(char c) {
        if (c >= '0' && c <= '9') return c - '0';
        if (c >= 'a' && c <= 'f') return c - 'a' + 10;
        if (c >= 'A' && c <= 'F') return c - 'A' + 10;
        return -1;
    }

    bool parse_hex4(unsigned& out) {
        if (pos_ + 4 > text_.size()) return fail("short \\u escape");
        out = 0;
        for (int i = 0; i < 4; ++i) {
            int h = hex_val(text_[pos_++]);
            if (h < 0) return fail("bad hex digit in \\u escape");
            out = out * 16 + static_cast<unsigned>(h);
        }
        return true;
    }

    // Encode a Unicode code point as UTF-8 (1-4 bytes).
    static void append_utf8(std::string& s, unsigned cp) {
        if (cp < 0x80) {
            s += static_cast<char>(cp);
        } else if (cp < 0x800) {
            s += static_cast<char>(0xC0 | (cp >> 6));
            s += static_cast<char>(0x80 | (cp & 0x3F));
        } else if (cp < 0x10000) {
            s += static_cast<char>(0xE0 | (cp >> 12));
            s += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
            s += static_cast<char>(0x80 | (cp & 0x3F));
        } else {
            s += static_cast<char>(0xF0 | (cp >> 18));
            s += static_cast<char>(0x80 | ((cp >> 12) & 0x3F));
            s += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
            s += static_cast<char>(0x80 | (cp & 0x3F));
        }
    }

    bool parse_string(std::string& out) {
        ++pos_;  // opening quote
        out.clear();
        while (true) {
            if (at_end()) return fail("unterminated string");
            char c = text_[pos_++];
            if (c == '"') return true;
            if (static_cast<unsigned char>(c) < 0x20) return fail("control character in string");
            if (c != '\\') { out += c; continue; }  // UTF-8 bytes pass through unchanged
            if (at_end()) return fail("unterminated escape");
            char e = text_[pos_++];
            switch (e) {
                case '"': out += '"'; break;
                case '\\': out += '\\'; break;
                case '/': out += '/'; break;
                case 'b': out += '\b'; break;
                case 'f': out += '\f'; break;
                case 'n': out += '\n'; break;
                case 'r': out += '\r'; break;
                case 't': out += '\t'; break;
                case 'u': {
                    unsigned cp;
                    if (!parse_hex4(cp)) return false;
                    // Characters above U+FFFF arrive as a UTF-16 surrogate pair:
                    // high (D800-DBFF) then low (DC00-DFFF).
                    // code point = 0x10000 + (high - 0xD800) * 0x400 + (low - 0xDC00)
                    if (cp >= 0xD800 && cp <= 0xDBFF) {
                        if (!match_word("\\u")) return fail("lone high surrogate");
                        unsigned lo;
                        if (!parse_hex4(lo)) return false;
                        if (lo < 0xDC00 || lo > 0xDFFF) return fail("bad low surrogate");
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) {
                        return fail("lone low surrogate");
                    }
                    append_utf8(out, cp);
                    break;
                }
                default:
                    return fail("bad escape");
            }
        }
    }
};

}  // namespace

bool parse(const std::string& text, Value& out, std::string* error) {
    Parser p(text);
    out = Value{};
    bool ok = p.parse_document(out);
    if (!ok && error) *error = p.error;
    return ok;
}

std::string quote(const std::string& s) {
    std::string out;
    out.reserve(s.size() + 2);
    out += '"';
    for (char c : s) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (static_cast<unsigned char>(c) < 0x20) {
                    char buf[8];
                    std::snprintf(buf, sizeof buf, "\\u%04x", static_cast<unsigned char>(c));
                    out += buf;
                } else {
                    out += c;
                }
        }
    }
    out += '"';
    return out;
}

}  // namespace json
}  // namespace sw
