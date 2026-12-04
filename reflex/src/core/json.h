// =============================================================================
// json.h - a minimal JSON reader + string escaper
//
// WHAT: json::parse(text, value, &error) turns one JSON document into a Value
//       tree; json::quote(s) turns a C++ string into a JSON string literal.
// WHY:  the IPC protocol with the Python side is small JSON objects such as
//       {"type":"alert","priority":1,"clip":"stop_wall","ttl_ms":1500,"t":1.7e9}.
//       We only need to read flat objects and write a few event types, so a
//       ~250-line parser we can explain line by line is better for the viva than
//       pulling in a large library. It follows RFC 8259 (strings with escapes and
//       \uXXXX incl. surrogate pairs, numbers, true/false/null, nesting).
// HOW:  recursive descent: parse_value() looks at the next character and calls
//       the parser for that type; arrays/objects call parse_value() for their
//       members. A depth limit stops a malicious "[[[[[[..." from blowing the
//       stack. Objects are stored as a vector of (key, value) pairs - lookups are
//       a linear scan, which is fastest anyway for 3-6 keys.
//       Writing is done by the protocol module with snprintf + quote().
// =============================================================================
#pragma once

#include <string>
#include <utility>
#include <vector>

namespace sw {
namespace json {

struct Value {
    enum class Type { Null, Bool, Number, String, Array, Object };
    Type type = Type::Null;
    bool b = false;
    double num = 0.0;
    std::string str;
    std::vector<Value> arr;
    std::vector<std::pair<std::string, Value>> obj;

    bool is_null() const { return type == Type::Null; }
    bool is_bool() const { return type == Type::Bool; }
    bool is_number() const { return type == Type::Number; }
    bool is_string() const { return type == Type::String; }
    bool is_array() const { return type == Type::Array; }
    bool is_object() const { return type == Type::Object; }

    // Object member lookup; returns nullptr if absent or if this is not an object.
    const Value* get(const std::string& key) const;
};

// Parses exactly one JSON value (surrounding whitespace allowed).
// Returns false and fills *error on failure.
bool parse(const std::string& text, Value& out, std::string* error = nullptr);

// Returns s as a quoted, escaped JSON string literal, e.g. ab"c -> "ab\"c".
std::string quote(const std::string& s);

}  // namespace json
}  // namespace sw
